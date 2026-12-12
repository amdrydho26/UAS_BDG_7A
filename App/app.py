"""Application entrypoint. MODE replaced per folder in the packaged release."""
import json
import os
import traceback
from pathlib import Path
from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context
from neo4j.exceptions import ClientError, DriverError, Neo4jError

from core import (APP_VERSION, DB, MODEL, LLM_MODELS, MAX_ROWS, PublicError, get_driver,
                  inspect_schema, generate_cypher, execute_generated,
                  answer_question, redact, to_visual_cypher,
                  build_vector_visual_cypher, check_groq_status, read_db)
from curriculum import curriculum_lookup, run_curriculum_lookup
from schedule import (ScheduleFilters, format_course_choices, format_schedule, read_schedule,
                      resolve_class_schedule, resolve_schedule_course, schedule_query)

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
        agnes_configured=bool(os.getenv('AGNES_API_KEY', '').strip()),
        models=LLM_MODELS,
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


def _parse_question() -> tuple[str, str]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get('question'), str):
        raise PublicError('Kirim pertanyaan sebagai teks dalam field question.', 400)
    question = payload['question'].strip()
    if not 3 <= len(question) <= 500:
        raise PublicError('Pertanyaan harus 3–500 karakter.', 400)
    provider = payload.get('provider', 'groq')
    if not isinstance(provider, str) or provider not in LLM_MODELS:
        raise PublicError('Pilih provider "groq" atau "agnes".', 400)
    return question, provider


def _has_values(rows: list[dict]) -> bool:
    return any(value is not None and value not in ('', [], {}) for row in rows for value in row.values())


def _retrieve_graph(question: str, schema: dict, provider: str) -> tuple[str, list[dict], str]:
    executed, rows, feedback = '', [], None
    for _ in range(2):
        cypher = None
        try:
            cypher = generate_cypher(question, schema, correction=feedback, provider=provider)
            if cypher is None or cypher == executed:
                if feedback is None:
                    return '', [], ''
                break
            rows = execute_generated(cypher)
            executed = cypher
            if _has_values(rows):
                return executed, rows, ''
            feedback = 'Cypher tidak mengembalikan nilai yang bisa dipakai. Periksa kecocokan filter dan skema.'
        except PublicError as exc:
            if exc.status != 422:
                return executed, rows, f'Pembuatan kueri gagal: {exc}'
            feedback = str(exc)
        except ClientError as exc:
            if not (exc.code or '').startswith('Neo.ClientError.Statement.'):
                return executed, rows, 'Pencarian graf tidak dapat dijalankan.'
            feedback = f'{exc.code}: {str(exc)[:300]}'
        except (DriverError, Neo4jError):
            return executed, rows, 'Pencarian graf sedang tidak tersedia.'
        if cypher:
            feedback += f'\nCypher sebelumnya:\n{cypher}'
    return executed, rows, '' if executed else 'Kueri graf yang sesuai belum dapat dijalankan.'


def _ask_pipeline(question: str, provider: str):
    """Yield live execution steps followed by the final Hybrid GraphRAG payload."""
    yield {'type': 'step', 'id': 1, 'label': 'Memeriksa skema graf Neo4j', 'state': 'active'}
    schema = inspect_schema()
    yield {'type': 'step', 'id': 1, 'label': 'Memeriksa skema graf Neo4j', 'state': 'done'}

    yield {'type': 'step', 'id': 2, 'label': 'Menyiapkan kueri Neo4j', 'state': 'active'}
    schedule_match = resolve_class_schedule(question, schema)
    lookup = resolve_schedule_course(question, schema) if schedule_match is None else None
    if lookup and lookup.course:
        schedule_match = ScheduleFilters(section=lookup.section, meeting_type=lookup.meeting_type, course=lookup.course)
    curriculum = curriculum_lookup(question, schema) if not (schedule_match or lookup) else None
    if schedule_match:
        cypher = schedule_query(schedule_match)
        query_label = ('Mencocokkan nama atau kode mata kuliah di Neo4j' if lookup
                       else 'Menyiapkan kueri jadwal kelas')
    elif lookup:
        cypher = ''
        query_label = 'Mencocokkan nama atau kode mata kuliah di Neo4j'
    elif curriculum:
        cypher = curriculum[0]
        query_label = 'Menyiapkan kueri kurikulum'
    else:
        cypher = ''
        query_label = 'Menyiapkan pencarian GraphRAG'
    yield {'type': 'step', 'id': 2, 'label': query_label, 'state': 'done'}

    rows = []
    vector_rows = []
    notices = []
    use_graphrag = not (schedule_match or lookup or curriculum)
    if cypher or use_graphrag:
        lookup_label = ('Menjalankan kueri jadwal' if schedule_match else 'Menjalankan kueri kurikulum'
                        if curriculum else 'Mencari bukti graf dan RPS' if MODE == 'hybrid' else 'Mencari bukti graf')
        yield {'type': 'step', 'id': 3, 'label': lookup_label, 'state': 'active'}
        if schedule_match:
            raw_rows = read_schedule(schedule_match)
        elif curriculum:
            cypher, raw_rows, curriculum_answer = run_curriculum_lookup(curriculum)
        else:
            cypher, raw_rows, notice = _retrieve_graph(question, schema, provider)
            if notice:
                notices.append(notice)
        rows = [redact(row) for row in raw_rows]
        if MODE == 'hybrid' and use_graphrag:
            try:
                vector_rows = [redact(row) for row in search_vectors(question)]
            except Exception:
                app.logger.warning('Pencarian semantik RPS gagal.', exc_info=True)
                notices.append('Pencarian semantik RPS tidak tersedia untuk jawaban ini.')
        counts = f'{len(rows)} hasil' if schedule_match or curriculum else f'{len(rows)} graf, {len(vector_rows)} vektor'
        yield {'type': 'step', 'id': 3, 'label': f'{lookup_label} ({counts})', 'state': 'done'}

    answer_step = 4 if cypher or use_graphrag else 3
    yield {'type': 'step', 'id': answer_step, 'label': 'Menyusun jawaban', 'state': 'active'}
    if schedule_match:
        answer = format_schedule(schedule_match, rows)
    elif lookup:
        answer = format_course_choices(lookup)
    elif curriculum:
        answer = curriculum_answer
    elif not _has_values(rows) and not vector_rows:
        answer = ('Pencarian belum dapat memastikan jawabannya.' if notices
                  else 'Tidak ada bukti yang cukup di database untuk menjawab pertanyaan ini.')
    else:
        summary_notice = 'Layanan penyusunan jawaban tidak tersedia.'
        try:
            answer = answer_question(question, cypher, rows, vector_rows, provider=provider)
        except PublicError as exc:
            answer = ''
            summary_notice = f'Penyusunan jawaban gagal: {exc}'
        if not answer:
            if _has_values(rows):
                answer = 'Kueri graf menghasilkan data, tetapi ringkasan tidak tersedia. Lihat panel **Data mentah**.'
            else:
                answer = 'Jawaban belum bisa disusun. Cuplikan RPS yang ditemukan dapat diperiksa di panel **Konteks semantik**.'
            notices.append(summary_notice)
    if notices:
        answer += '\n\n' + ' '.join(notices)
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
            'warnings': notices,
            'result_count': len(rows),
            'mode': MODE,
            'database': DB,
            'provider': provider,
            'model': LLM_MODELS[provider],
        },
    }


@app.post('/api/ask')
def ask():
    question, provider = _parse_question()
    result = {}
    for event in _ask_pipeline(question, provider):
        if event['type'] == 'result':
            result = event['data']
    return jsonify(result)


@app.post('/api/ask_stream')
def ask_stream():
    """Stream real execution step progress and final result as NDJSON."""
    question, provider = _parse_question()

    def generate():
        try:
            for event in _ask_pipeline(question, provider):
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
