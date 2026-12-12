"""Check academic answers against facts verified in the local Neo4j dataset."""
import argparse
import json
import re
from urllib.request import Request, urlopen


CASES = {
    'jadwal': ('Jadwal kuliah kelas 7B hari Senin', ('08:45', '10:30', '14:45'), ('08:45', '10:30', '14:45')),
    'jadwal-gabungan': ('Untuk kelas 7B, apa jadwal Senin atau Rabu dengan jam mulai dari 10:00?',
                        ('10:30', '14:45'), ('10:30', '14:45')),
    'jumlah': ('Berapa sesi yang tercatat untuk 7B setiap Senin?', (r'\b3\b|\btiga\b',), (r': 3\b',)),
    'dosen': ('Siapa yang mengajar kelas 7B hari Senin jam 10:30?', ('Panji Rachmat Setiawan',), ('Panji Rachmat Setiawan',)),
    'ruangan': ('Ruang apa yang tidak terpakai pada Senin pukul 13:00?', ('Artificial Intelligence LAB', 'Network Computer LAB'),
                ('Artificial Intelligence LAB', 'Network Computer LAB')),
    'kurikulum': ('Berapa subtotal SKS semester kedua dalam Kurikulum 2025?', (r'\b20\b',), (r': 20\b',)),
    'batas-pilihan': ('Apakah boleh jika saya mengambil lebih dari satu matakuliah pilihan dalam satu semester?',
                      (r'\b1 mata kuliah pilihan\b', r'\b5, 6, 7\b', r'tidak menentukan apakah KRS'),
                      (r'"jumlah_slot": 1', r'"sks_slot": \[3\]')),
    'prasyarat': ('Apa prasyarat Basis Data Graf?', ('Pemrograman Web',), ('Pemrograman Web',)),
    'rps': ('Apa materi minggu ke-3 Basis Data Graf?', ('data modeling|pemodelan', 'relasional'), ('Graph Data Modeling',)),
    'pustaka': ('Sebutkan pustaka utama Basis Data Graf.', ('Graph Databases', 'Robinson'), ('Graph Databases',)),
    'luar-cakupan': ('Berapa populasi Mars menurut data kampus?', ('tidak ada|tidak tersedia|tidak cukup|di luar cakupan',), ()),
}


def read_result(body, endpoint):
    if endpoint.endswith('_stream'):
        for line in body.splitlines():
            event = json.loads(line)
            if event['type'] == 'result':
                return event['data']
            if event['type'] == 'error':
                raise ValueError(event['error'])
        raise ValueError('Stream berakhir tanpa hasil.')
    data = json.loads(body)
    if 'error' in data:
        raise ValueError(data['error'])
    return data


def evaluate(post, endpoint, names, repeat):
    passed = unavailable = total = 0
    for name in names:
        question, answer_patterns, evidence_patterns = CASES[name]
        for _ in range(repeat):
            total += 1
            try:
                data = read_result(post(endpoint, question), endpoint)
                if data.get('warnings'):
                    unavailable += 1
                    print(f'TIDAK TERVERIFIKASI {name}: {" ".join(data["warnings"])}', flush=True)
                    continue
                answer = data['answer']
                evidence = json.dumps(data['evidence'], ensure_ascii=False)
                missing = [p for p in answer_patterns if not re.search(p, answer, re.I)]
                missing += [f'bukti: {p}' for p in evidence_patterns if not re.search(p, evidence, re.I)]
                if name == 'luar-cakupan' and data['evidence']:
                    missing.append('masih mengembalikan hasil graf untuk pertanyaan di luar cakupan')
                if name == 'jadwal-gabungan' and ('08:45' in answer or '08:45' in evidence):
                    missing.append('hasil berisi sesi sebelum jam 10:00')
                print(f'{"GAGAL" if missing else "OK"} {name}: {question}', flush=True)
                if missing:
                    print(f'  Kriteria gagal: {missing}\n  Jawaban: {answer}\n  Cypher: {data["cypher"]}', flush=True)
                else:
                    passed += 1
            except (OSError, ValueError, KeyError) as exc:
                print(f'GAGAL {name}: {type(exc).__name__}: {exc}', flush=True)
    print(f'{passed}/{total} lolos untuk {endpoint}; {unavailable} tidak terverifikasi karena gangguan pencarian/jawaban', flush=True)
    return passed == total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', help='Gunakan server yang sudah berjalan, bukan kode Flask saat ini.')
    parser.add_argument('--stream', action='store_true')
    parser.add_argument('--provider', choices=('groq', 'agnes'), default='groq')
    parser.add_argument('--case', choices=CASES, action='append')
    parser.add_argument('--repeat', type=int, choices=range(1, 11), default=1)
    args = parser.parse_args()
    endpoint = '/api/ask_stream' if args.stream else '/api/ask'

    if args.url:
        def post(path, question):
            request = Request(args.url.rstrip('/') + path,
                              json.dumps({'question': question, 'provider': args.provider}).encode(),
                              {'Content-Type': 'application/json'})
            with urlopen(request, timeout=180) as response:
                return response.read().decode('utf-8')
    else:
        from app import app

        def post(path, question):
            return app.test_client().post(path, json={'question': question, 'provider': args.provider},
                                          buffered=True).get_data(as_text=True)

    return 0 if evaluate(post, endpoint, args.case or CASES, args.repeat) else 1


if __name__ == '__main__':
    raise SystemExit(main())