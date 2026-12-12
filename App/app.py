"""Application entrypoint. MODE replaced per folder in the packaged release."""
import json
import os
import traceback
from pathlib import Path
from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context

from core import (APP_VERSION, DB, MODEL, MAX_ROWS, PublicError, get_driver,
                  inspect_schema, generate_cypher, execute_generated,
                  answer_question, redact, to_visual_cypher,
                  build_vector_visual_cypher, check_groq_status, read_db)
from curriculum import curriculum_lookup, run_curriculum_lookup
from schedule import format_course_choices, format_schedule, read_schedule, resolve_schedule_course, schedule_query

MODE = 'hybrid'
PORT = int(os.getenv('APP_PORT', '5067'))
ROOT = Path(__file__).parent
FRONTEND_DIST = ROOT.parent / 'frontend' / 'dist'
app = Flask(__name__, static_folder=str(FRONTEND_DIST), static_url_path='')
app.config['TRUSTED_HOSTS'] = ['127.0.0.1', 'localhost', '[::1]']

if MODE == 'hybrid':
    from vector_store import cache_status, search_vectors, build_index


def _frontend_index() -> Path:
    return FRONTEND_DIST / 'index.html'


@app.get('/')
def home():
    if _frontend_index().is_file():
        return send_from_directory(FRONTEND_DIST, 'index.html')
    return jsonify(
        error='Frontend belum dibangun. Jalankan "npm run build" di folder frontend '
              'atau jalankan run.bat dari root proyek.'
    ), 503


@app.get('/favicon.ico')
def favicon():
    return '', 204


@app.get('/api/neo4j-config')
def neo4j_config():
    """Pass the local Neo4j connection to the browser NeoVis client."""
    uri = os.getenv('NEO4J_URI', 'bolt://127.0.0.1:7687')
    if uri.startswith('neo4j://'):
        uri = uri.replace('neo4j://', 'bolt://')
    response = jsonify(
        serverUrl=uri,
        serverUser=os.getenv('NEO4J_USERNAME', 'neo4j'),
        serverPassword=os.getenv('NEO4J_PASSWORD', ''),
        database=os.getenv('NEO4J_DATABASE', 'neo4j')
    )
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.get('/api/health')
def health():
    return jsonify(ok=True, application='GraphRAG Dinamis', version=APP_VERSION,
                   mode=MODE, port=PORT, ask_method='POST')


@app.get('/api/schema')
def schema():
    refresh = request.args.get('refresh', '0') == '1'
    return jsonify(inspect_schema(refresh=refresh))


@app.get('/api/status')
def status():
    neo4j_ready = False
    neo4j_error = ''
    node_labels = 0
    relationship_types = 0
    label_counts = {}
    try:
        get_driver().verify_connectivity()
        graph = inspect_schema()
        neo4j_ready = True
        node_labels = len(graph['nodes'])
        relationship_types = len(graph['relationships'])
        rows = read_db(
            "MATCH (n) UNWIND labels(n) AS lbl "
            "WITH lbl WHERE lbl <> 'ChunkRPS' "
            "RETURN lbl, count(*) AS cnt",
            max_rows=30,
        )
        label_counts = {r['lbl']: r['cnt'] for r in rows}
    except Exception as exc:
        neo4j_error = f'{type(exc).__name__}: {str(exc)[:120]}'

    groq_info = check_groq_status(force=request.args.get('refresh', '0') == '1')
    extra = {'vector': cache_status()} if (MODE == 'hybrid' and neo4j_ready) else {}
    return jsonify(
        neo4j='connected' if neo4j_ready else 'disconnected',
        neo4j_ready=neo4j_ready,
        neo4j_error=neo4j_error,
        groq_ready=groq_info['ready'],
        groq_error=groq_info['error'],
        db=DB,
        model=MODEL,
        mode=MODE,
        node_labels=node_labels,
        relationship_types=relationship_types,
        label_counts=label_counts,
        **extra,
    )


@app.get('/api/ask')
def ask_get():
    return jsonify(error='Endpoint ini menerima POST JSON: {"question":"..."}.'), 405


def _parse_question() -> str:
    payload = request.get_json(silent=True) or {}
    question = str(payload.get('question') or '').strip()
    if not 3 <= len(question) <= 500:
        raise PublicError('Pertanyaan harus 3–500 karakter.', 400)
    return question


def _execute_with_retry(question: str, schema: dict, cypher: str) -> tuple[str, list[dict]]:
    try:
        return cypher, execute_generated(cypher)
    except Exception as exc:
        feedback = f'{type(exc).__name__}: {str(exc)[:260]}'
        try:
            cypher = generate_cypher(question, schema, correction=feedback)
            return cypher, execute_generated(cypher)
        except PublicError:
            raise
        except Exception as second:
            raise PublicError(
                'Cypher tidak berhasil dieksekusi setelah 1x perbaikan: '
                f'{type(second).__name__}: {str(second)[:240]}',
                422,
            ) from second


def _ask_pipeline(question: str):
    """Yield live execution steps followed by the final Hybrid GraphRAG payload."""
    yield {'type': 'step', 'id': 1, 'label': 'Memeriksa skema graf Neo4j', 'state': 'active'}
    schema = inspect_schema()
    yield {'type': 'step', 'id': 1, 'label': 'Memeriksa skema graf Neo4j', 'state': 'done'}

    yield {'type': 'step', 'id': 2, 'label': 'Menyiapkan kueri Neo4j', 'state': 'active'}
    lookup = resolve_schedule_course(question, schema)
    curriculum = curriculum_lookup(question, schema) if not lookup else None
    schedule_match = (lookup.course, lookup.section, lookup.meeting_type) if lookup and lookup.course else None
    if lookup:
        cypher = schedule_query(*schedule_match) if schedule_match else ''
        query_label = 'Mencocokkan nama atau kode mata kuliah di Neo4j'
    elif curriculum:
        cypher = curriculum[0]
        query_label = 'Menyiapkan kueri kurikulum'
    else:
        cypher = generate_cypher(question, schema)
        query_label = 'Menerjemahkan pertanyaan ke kueri Cypher'
    yield {'type': 'step', 'id': 2, 'label': query_label, 'state': 'done'}

    rows = []
    vector_rows = []
    if cypher:
        lookup_label = ('Menjalankan kueri jadwal' if lookup else 'Menjalankan kueri kurikulum'
                        if curriculum else 'Menjalankan kueri graf & pencarian semantik')
        yield {'type': 'step', 'id': 3, 'label': lookup_label, 'state': 'active'}
        if schedule_match:
            raw_rows = read_schedule(*schedule_match)
        elif curriculum:
            cypher, raw_rows, curriculum_answer = run_curriculum_lookup(curriculum)
        else:
            cypher, raw_rows = _execute_with_retry(question, schema, cypher)
        rows = redact(raw_rows)
        if MODE == 'hybrid' and not (lookup or curriculum):
            try:
                vector_rows = search_vectors(question)
            except Exception as exc:
                raise PublicError(
                    'Vector Search belum siap: '
                    f'{type(exc).__name__}: {str(exc)[:280]}. '
                    'Jalankan scripts/import_rps.cypher di Neo4j Browser.',
                    503,
                ) from exc
        counts = f'{len(rows)} hasil' if lookup or curriculum else f'{len(rows)} graf, {len(vector_rows)} vektor'
        yield {'type': 'step', 'id': 3, 'label': f'{lookup_label} ({counts})', 'state': 'done'}

    answer_step = 4 if cypher else 3
    yield {'type': 'step', 'id': answer_step, 'label': 'Menyusun jawaban', 'state': 'active'}
    if schedule_match:
        answer = format_schedule(*schedule_match, rows)
    elif lookup:
        answer = format_course_choices(lookup)
    elif curriculum:
        answer = curriculum_answer
    else:
        answer = answer_question(question, cypher, rows, vector_rows)
    visual_cypher = (
        to_visual_cypher(cypher)
        if rows
        else (build_vector_visual_cypher(vector_rows) if vector_rows else to_visual_cypher(cypher))
    )
    yield {'type': 'step', 'id': answer_step, 'label': 'Menyusun jawaban', 'state': 'done'}

    yield {
        'type': 'result',
        'data': {
            'answer': answer,
            'cypher': cypher,
            'visual_cypher': visual_cypher,
            'evidence': rows,
            'vector_evidence': vector_rows,
            'result_count': len(rows),
            'mode': MODE,
            'database': DB,
            'model': MODEL,
        },
    }


@app.post('/api/ask')
def ask():
    question = _parse_question()
    result = {}
    for event in _ask_pipeline(question):
        if event['type'] == 'result':
            result = event['data']
    return jsonify(result)


@app.post('/api/ask_stream')
def ask_stream():
    """Stream real execution step progress and final result as NDJSON."""
    question = _parse_question()

    def generate():
        try:
            for event in _ask_pipeline(question):
                yield json.dumps(event, ensure_ascii=False) + '\n'
        except PublicError as exc:
            yield json.dumps({'type': 'error', 'error': str(exc)}, ensure_ascii=False) + '\n'
        except Exception as exc:
            print('ERROR:', type(exc).__name__, str(exc), flush=True)
            traceback.print_exc()
            yield json.dumps(
                {'type': 'error', 'error': f'Kesalahan server ({type(exc).__name__}). Periksa terminal Flask.'},
                ensure_ascii=False,
            ) + '\n'

    return Response(stream_with_context(generate()), mimetype='application/x-ndjson')


@app.errorhandler(404)
def not_found(exc):
    if request.path.startswith('/api/'):
        return jsonify(error='Endpoint tidak ditemukan.'), 404
    if not request.path.startswith('/assets/') and _frontend_index().is_file():
        return send_from_directory(FRONTEND_DIST, 'index.html')
    return jsonify(error='Tidak ditemukan.'), 404


@app.errorhandler(PublicError)
def public_error(exc):
    return jsonify(error=str(exc)), exc.status


@app.errorhandler(400)
def bad_request(exc):
    return jsonify(error='Permintaan tidak valid.'), 400


@app.errorhandler(Exception)
def unexpected(exc):
    print('ERROR:', type(exc).__name__, str(exc), flush=True)
    traceback.print_exc()
    return jsonify(error=f'Kesalahan server ({type(exc).__name__}). Periksa terminal Flask.'), 500


if __name__ == '__main__':
    print(f'\nGraphRAG Dinamis [{MODE}], port {PORT}, database: {DB}\n', flush=True)
    app.run(host='127.0.0.1', port=PORT, debug=False)
