import unittest
from pathlib import Path
from unittest.mock import patch

from app import app
from curriculum import curriculum_lookup
from import_kurikulum import load_curriculum, resolve_catalog
from schedule import resolve_schedule_course


SCHEMA = {'nodes': [{'label': 'Kurikulum'}, {'label': 'Matakuliah', 'properties': {'kode_kurikulum': 'string'}}], 'relationships': [
    {'type': 'BAGIAN_DARI'}, {'type': 'UNTUK_KELAS'},
]}


class ImportCurriculumTest(unittest.TestCase):
    def test_workbook_totals_and_cohort_note(self):
        root = Path(__file__).resolve().parents[2]
        workbook = root / 'Kurikulum 2025.xlsx'
        if not workbook.is_file():
            self.skipTest('Workbook revisi tidak tersedia di root repositori.')
        data = load_curriculum(workbook)
        self.assertEqual(len(data['courses']), 63)
        self.assertEqual(data['curriculum']['total_sks'], 144)
        self.assertEqual([row['semester'] for row in data['slots']], [5, 6, 7])
        course = next(row for row in data['courses'] if row['nama_mk'] == 'Islam dan Keilmuan')
        self.assertEqual((course['semester'], course['angkatan_khusus'], course['semester_khusus']), (4, 2025, 3))
        ai = {row['nama_mk'] for row in data['courses'] if row.get('bidang_pilihan') == 'Artificial Intelligence'}
        self.assertEqual(ai, {'Mesin Penerjemah', 'Pemrosesan Bahasa Alamiah', 'Pembelajaran Mendalam',
                              'Visi Komputer', 'Internet of Things'})
        self.assertTrue(all(row['jenis_mk'] == 'Pilihan' for row in data['courses'] if row['nama_mk'] in ai))

    def test_source_code_conflict_is_rejected(self):
        data = {'courses': [{'kode_kurikulum': 'STI123', 'nama_mk': 'Basis Data 1', 'baris_sumber': 9}]}
        catalog = [{'kode': 'STI124', 'nama': 'BASIS DATA I'}, {'kode': 'STI123', 'nama': 'BASIS DATA II'}]
        with self.assertRaisesRegex(ValueError, 'bertentangan'):
            resolve_catalog(data, catalog)


class CurriculumLookupTest(unittest.TestCase):
    @patch('schedule.read_db', side_effect=[[], [{'kode_mk': 'STI2547176', 'nama_mk': 'TEKNOLOGI IMERSIF'}]])
    def test_schedule_resolves_workbook_code_to_canonical_code(self, read):
        result = resolve_schedule_course('jadwal STI2547162 kelas 7A', SCHEMA)
        self.assertEqual(result.course['kode_mk'], 'STI2547176')
        self.assertEqual(result.section, '7A')
        self.assertIn('m.kode_kurikulum', read.call_args.args[0])

    @patch('app.generate_cypher')
    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('curriculum.read_db')
    def test_cohort_question_uses_graph_without_llm(self, read, _, llm):
        read.return_value = [{'nama_mk': 'Islam dan Keilmuan', 'angkatan': 2025,
                              'semester_reguler': 4, 'semester_efektif': 3, 'catatan': 'Catatan angkatan'}]
        result = app.test_client().post('/api/ask', json={'question': 'Kapan angkatan 2025 mengambil Islam dan Keilmuan?'})
        self.assertEqual(result.status_code, 200)
        self.assertIn('semester 3', result.json['answer'])
        self.assertIn('semester 4', result.json['answer'])
        self.assertEqual(read.call_args.args[1]['nama'], 'islam dan keilmuan')
        llm.assert_not_called()

    def test_unrelated_question_falls_back_to_graphrag(self):
        self.assertIsNone(curriculum_lookup('Apa materi minggu ke-3 Basis Data 1?', SCHEMA))

    def test_elective_filters_accept_different_field_and_semester_phrasings(self):
        for question, expected in (
            ('Daftar mata kuliah pilihan semester 7 bidang AI', {'bidang': 'artificial intelligence', 'semester': 7}),
            ('Sebutkan MK pilihan pengembangan berbasis platform yang ditawarkan di semester ke-7 Kurikulum 2025',
             {'bidang': 'platform-based development', 'semester': 7}),
            ('Apa saja mata kuliah pilihan bidang Network, Communication & Security pada semester 6?',
             {'bidang': 'network, communication & security', 'semester': 6}),
            ('Apa saja mata kuliah pilihan semester 7?', {'semester': 7}),
        ):
            with self.subTest(question=question):
                query, params, _ = curriculum_lookup(question, SCHEMA)
                self.assertIn('MENAWARKAN_OPSI', query)
                self.assertEqual(params, {'tahun': 2025, **expected})

    def test_elective_lookup_does_not_ignore_unrecognized_criteria(self):
        self.assertIsNone(curriculum_lookup('Daftar mata kuliah pilihan bidang AI dan keamanan semester 7', SCHEMA))
        self.assertIsNone(curriculum_lookup('Daftar mata kuliah pilihan bidang AI semester 9', SCHEMA))

    @patch('app.generate_cypher')
    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('curriculum.read_db')
    def test_elective_field_queries_only_electives_from_existing_courses(self, read, _, llm):
        read.return_value = [{'tahun': 2025, 'bidang_pilihan': 'Artificial Intelligence', 'semester': 7,
                              'kode_kurikulum': 'STI2547264', 'nama_mk': 'Pembelajaran Mendalam', 'total_sks': 3}]
        result = app.test_client().post('/api/ask', json={'question': 'Apakah saja mata kuliah pilihan bidang kecerdasan buatan?'})
        self.assertEqual(result.status_code, 200)
        self.assertIn('Pembelajaran Mendalam', result.json['answer'])
        cypher, params = read.call_args.args
        self.assertIn("m:Matakuliah {tahun_kurikulum: $tahun, jenis_mk: 'Pilihan'}", cypher)
        self.assertIn('toLower(m.bidang_pilihan)', cypher)
        self.assertEqual(params, {'tahun': 2025, 'bidang': 'artificial intelligence'})
        self.assertTrue(result.json['visual_cypher'].endswith('RETURN m LIMIT 35'))
        llm.assert_not_called()

    @patch('app.search_vectors')
    @patch('app.generate_cypher')
    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('curriculum.read_db')
    def test_elective_field_and_semester_use_slot_graph(self, read, _, llm, vectors):
        read.return_value = [
            {'tahun': 2025, 'bidang_pilihan': 'Artificial Intelligence', 'semester': 7, 'sks_slot': 3,
             'kode_kurikulum': code, 'nama_mk': name, 'total_sks': 3}
            for code, name in (('STI2547268', 'Internet of Things'), ('STI2547264', 'Pembelajaran Mendalam'),
                               ('STI2547267', 'Visi Komputer'))
        ]
        question = 'Apakah saja mata kuliah pilihan bidang kecerdasan buatan yang bisa saya ambil pada semester 7?'
        result = app.test_client().post('/api/ask', json={'question': question})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json['result_count'], 3)
        self.assertIn('semester 7', result.json['answer'])
        self.assertIn('Alokasi slot pilihan semester ini: **3 SKS**', result.json['answer'])
        for row in read.return_value:
            self.assertIn(row['nama_mk'], result.json['answer'])
        query, params = read.call_args.args
        self.assertIn('(p:SlotPilihan {tahun: $tahun, semester: $semester})-[:MENAWARKAN_OPSI]', query)
        self.assertIn("m:Matakuliah {tahun_kurikulum: $tahun, jenis_mk: 'Pilihan'}", query)
        self.assertIn('toLower(m.bidang_pilihan) = $bidang', query)
        self.assertEqual(params, {'tahun': 2025, 'semester': 7, 'bidang': 'artificial intelligence'})
        self.assertTrue(result.json['visual_cypher'].endswith('RETURN m, p, r_1 LIMIT 35'))
        self.assertEqual(result.json['vector_evidence'], [])
        llm.assert_not_called()
        vectors.assert_not_called()


if __name__ == '__main__':
    unittest.main()