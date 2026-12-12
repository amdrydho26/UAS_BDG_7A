"""Export or import the academic graph as a portable, data-only snapshot."""
import argparse
import gzip
import json
from collections import defaultdict
from pathlib import Path

from neo4j.exceptions import DriverError, Neo4jError

from core import DB, PublicError, get_driver, quote_ident


DEFAULT_SNAPSHOT = Path(__file__).resolve().parents[1] / 'Data' / 'neo4j' / 'akademik.json.gz'
UNIQUE_KEYS = {
    'Matakuliah': ('unique_matakuliah', 'kode_mk'),
    'Dosen': ('unique_dosen', 'dosen_id'),
    'Kelas': ('unique_kelas', 'nama_kelas'),
    'Ruangan': ('unique_ruangan', 'kode_ruangan'),
    'Jadwal': ('unique_jadwal', 'jadwal_id'),
    'CPL': ('unique_cpl', 'kode_cpl'),
    'CPMK': ('unique_cpmk', 'cpmk_id'),
    'Pertemuan': ('unique_pertemuan', 'pertemuan_id'),
    'Pustaka': ('unique_pustaka', 'pustaka_id'),
    'ChunkRPS': ('unique_chunk_rps', 'chunk_id'),
    'Kurikulum': ('unique_kurikulum_tahun', 'tahun'),
}
LABELS = set(UNIQUE_KEYS) | {'SemesterKurikulum', 'SlotPilihan'}
RELATIONSHIPS = {
    'BAGIAN_DARI', 'BAGIAN_DARI_RPS', 'BERLANGSUNG_DI', 'MEMBUTUHKAN_PRASYARAT',
    'MEMILIKI_CPMK', 'MEMILIKI_PERTEMUAN', 'MEMILIKI_SEMESTER', 'MEMILIKI_SLOT_PILIHAN',
    'MEMUAT_MK', 'MENAWARKAN_OPSI', 'MENDUKUNG_CPL', 'MENGAJAR', 'MENGAMBIL',
    'MENGAMPU', 'MEREFERENSI', 'UNTUK_KELAS',
}
INDEXES = (
    'CREATE FULLTEXT INDEX matakuliahIndex IF NOT EXISTS FOR (m:Matakuliah) ON EACH [m.nama_mk]',
    'CREATE FULLTEXT INDEX dosenIndex IF NOT EXISTS FOR (d:Dosen) ON EACH [d.nama_dosen]',
    'CREATE FULLTEXT INDEX ruanganIndex IF NOT EXISTS FOR (r:Ruangan) ON EACH [r.kode_ruangan, r.gedung]',
    '''CREATE VECTOR INDEX rps_chunk_embedding IF NOT EXISTS FOR (ch:ChunkRPS) ON (ch.embedding)
OPTIONS {indexConfig: {`vector.dimensions`: 384, `vector.similarity_function`: 'cosine'}}''',
)
NODE_QUERY = '''MATCH (n) RETURN elementId(n) AS id, labels(n) AS labels, properties(n) AS props
ORDER BY id'''
REL_QUERY = '''MATCH (a)-[r]->(b)
RETURN elementId(a) AS start, elementId(b) AS end, type(r) AS type, properties(r) AS props
ORDER BY elementId(r)'''


def export_graph(tx):
    nodes = [dict(record) for record in tx.run(NODE_QUERY)]
    ids = {node['id']: number for number, node in enumerate(nodes)}
    for node in nodes:
        node['id'] = ids[node['id']]
        node['labels'].sort()
    relationships = [dict(record) for record in tx.run(REL_QUERY)]
    for rel in relationships:
        rel['start'] = ids[rel['start']]
        rel['end'] = ids[rel['end']]
    snapshot = {'version': 1, 'nodes': nodes, 'relationships': relationships}
    validate_snapshot(snapshot)
    return snapshot


def validate_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get('version') != 1
            or not isinstance(snapshot.get('nodes'), list) or not snapshot['nodes']
            or not isinstance(snapshot.get('relationships'), list)):
        raise ValueError('Format snapshot Neo4j tidak didukung atau daftar node kosong.')
    ids = set()
    for node in snapshot['nodes']:
        if (type(node['id']) is not int or node['id'] in ids or not node['labels']
                or not set(node['labels']) <= LABELS or not isinstance(node['props'], dict)):
            raise ValueError('Snapshot memuat ID, label, atau properti node yang tidak valid.')
        ids.add(node['id'])
    for rel in snapshot['relationships']:
        if (rel['type'] not in RELATIONSHIPS or rel['start'] not in ids or rel['end'] not in ids
                or not isinstance(rel['props'], dict)):
            raise ValueError('Snapshot memuat relasi yang tidak valid.')


def check_empty(tx):
    if tx.run('MATCH (n) RETURN 1 LIMIT 1').single():
        raise ValueError(f"Database '{DB}' tidak kosong. Gunakan instance Neo4j baru; tidak ada data yang dihapus.")


def import_graph(tx, snapshot):
    check_empty(tx)
    groups = defaultdict(list)
    for node in snapshot['nodes']:
        groups[tuple(node['labels'])].append(node)
    ids = {}
    for labels, rows in groups.items():
        pattern = ':'.join(quote_ident(label) for label in labels)
        result = tx.run(f'''UNWIND $rows AS row
CREATE (n:{pattern}) SET n = row.props
RETURN row.id AS id, elementId(n) AS element''', rows=rows)
        ids.update((record['id'], record['element']) for record in result)

    groups = defaultdict(list)
    for rel in snapshot['relationships']:
        groups[rel['type']].append({**rel, 'start': ids[rel['start']], 'end': ids[rel['end']]})
    for kind, rows in groups.items():
        summary = tx.run(f'''UNWIND $rows AS row
MATCH (a), (b) WHERE elementId(a) = row.start AND elementId(b) = row.end
CREATE (a)-[r:{quote_ident(kind)}]->(b) SET r = row.props''', rows=rows).consume()
        if summary.counters.relationships_created != len(rows):
            raise ValueError(f'Tidak semua relasi {kind} berhasil dibuat.')


def prepare_schema(session):
    for label, (name, key) in UNIQUE_KEYS.items():
        session.run(f'CREATE CONSTRAINT {name} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{key} IS UNIQUE').consume()
    for index in INDEXES:
        session.run(index).consume()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('export', 'import'))
    parser.add_argument('file', nargs='?', type=Path, help='File snapshot .json.gz')
    args = parser.parse_args()
    if args.action == 'export' and args.file is None:
        parser.error('Ekspor memerlukan path tujuan baru, misalnya backups/akademik.json.gz.')
    path = args.file or DEFAULT_SNAPSHOT

    try:
        if args.action == 'import':
            with gzip.open(path, 'rt', encoding='utf-8') as source:
                snapshot = json.load(source)
            validate_snapshot(snapshot)
        with get_driver() as driver, driver.session(database=DB) as session:
            if args.action == 'export':
                snapshot = session.execute_read(export_graph)
                encoded = json.dumps(snapshot, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as output:
                    output.write(gzip.compress(encoded, mtime=0))
            else:
                session.execute_read(check_empty)
                prepare_schema(session)
                session.execute_write(import_graph, snapshot)
                session.run('CALL db.awaitIndexes(120)').consume()
    except (DriverError, Neo4jError, PublicError, OSError, EOFError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'Gagal: {exc}\n')
    print(f"{DB}: {len(snapshot['nodes'])} node, {len(snapshot['relationships'])} relasi ({path}).")


if __name__ == '__main__':
    main()