import json
import unittest
from unittest.mock import PropertyMock, patch

from neo4j.exceptions import ClientError

from app import app
from core import PublicError
from schedule import resolve_class_schedule, resolve_schedule_course


COURSE = {'kode_mk': 'STI2547176', 'nama_mk': 'TEKNOLOGI IMERSIF'}
SCHEMA = {'nodes': [], 'relationships': [{'type': 'BAGIAN_DARI'}, {'type': 'UNTUK_KELAS'}]}
CATALOG = [COURSE, {'kode_mk': 'STI1', 'nama_mk': 'BASIS DATA I'},
           {'kode_mk': 'STI2', 'nama_mk': 'BASIS DATA II'}]
ROW = {
    **COURSE, 'jadwal_id': 'JAD042', 'kelas': '7A', 'hari': 'Senin',
    'jam_mulai': '13:00', 'jam_selesai': '14:40', 'tipe_pertemuan': 'Praktikum',
    'ruangan': 'Computer System LAB', 'gedung': 'TEKNIK C', 'dosen': 'PANJI RACHMAT SETIAWAN',
}
THEORY_7A = {**ROW, 'jadwal_id': 'JAD182', 'hari': 'Kamis', 'tipe_pertemuan': 'Teori'}
PRACTICUM_7B = {**ROW, 'jadwal_id': 'JAD030', 'kelas': '7B', 'jam_mulai': '10:30', 'jam_selesai': '12:10'}
THEORY_7B = {**PRACTICUM_7B, 'jadwal_id': 'JAD031', 'tipe_pertemuan': 'Teori',
             'jam_mulai': '14:45', 'jam_selesai': '16:25'}
GRAPH_DB_7B = {**THEORY_7B, 'jadwal_id': 'JAD029', 'kode_mk': 'STI3', 'nama_mk': 'BASIS DATA GRAF',
               'jam_mulai': '08:45', 'jam_selesai': '10:25'}


class ResolveClassScheduleTest(unittest.TestCase):
    def test_class_day_and_meeting_type_are_normalized(self):
        for question, expected in (
            ('Jadwal kuliah kelas 7B hari Senin', ('7B', 'Senin', None)),
            ('jadwal kelas 7 b pada hari SENIN?', ('7B', 'Senin', None)),
            ('jadwal Senin untuk kelas 7B', ('7B', 'Senin', None)),
            ('jadwal praktikum hari Jum’at kelas 7B', ('7B', 'Jumat', 'praktikum')),
            ('jadwal kelas 7B', ('7B', None, None)),
        ):
            with self.subTest(question=question):
                criteria = resolve_class_schedule(question, SCHEMA)
                self.assertIsNotNone(criteria)
                self.assertIsNone(criteria.course)
                self.assertEqual((criteria.section, criteria.day, criteria.meeting_type), expected)

    def test_unhandled_filters_are_not_silently_dropped(self):
        for question in (
            'jadwal teknologi imersif kelas 7B',
            'jadwal kelas 7B hari Senin jam 08:45',
            'jadwal kelas 7B hari ini',
            'jadwal kelas 7B hari Senin dan Rabu',
            'jadwal kelas 7 hari Senin',
        ):
            with self.subTest(question=question):
                self.assertIsNone(resolve_class_schedule(question, SCHEMA))
        self.assertIsNone(resolve_class_schedule('jadwal kelas 7B hari Senin', {'relationships': []}))


class ResolveScheduleTest(unittest.TestCase):
    @patch('schedule.read_db', return_value=[COURSE])
    def test_exact_name_and_code_skip_fulltext(self, read):
        questions = (
            ('Jadwal kelas 7 a untuk mata kuliah TEKNOLOGI  IMERSIF kapan?', '7A'),
            ('jadwal sti2547176 kelas 7a', '7A'),
            ('Kapan jadwal teknologi imersif', None),
        )
        for question, section in questions:
            with self.subTest(question=question):
                read.reset_mock()
                lookup = resolve_schedule_course(question, SCHEMA)
                self.assertEqual((lookup.course, lookup.section), (COURSE, section))
                self.assertEqual(read.call_count, 1)
                self.assertNotIn('fulltext', read.call_args.args[0])

    @patch('schedule.read_db')
    def test_fulltext_matches_one_or_multiple_typos(self, read):
        calculus = {'kode_mk': 'STI2541111', 'nama_mk': 'KALKULUS'}
        for name, search, expected in (
            ('teknologi imersive', 'teknologi~2 AND imersive~2', COURSE),
            ('teknologi immersive', 'teknologi~2 AND (immersive~2 OR "imersif")', COURSE),
            ('teknolgi imersve', 'teknolgi~2 AND imersve~2', COURSE),
            ('kalklus', 'kalklus~2', calculus),
            ('kalkuuls', 'kalkuuls~2', calculus),
        ):
            with self.subTest(name=name):
                read.side_effect = [[], [expected]]
                lookup = resolve_schedule_course(f'jadwal {name} kelas 7A', SCHEMA)
                self.assertEqual((lookup.course, lookup.section), (expected, '7A'))
                query, params = read.call_args.args
                self.assertIn("db.index.fulltext.queryNodes('matakuliahIndex', $search)", query)
                self.assertEqual(params, {'search': search})

    @patch('schedule.read_db', return_value=[{'kode_mk': 'STI3', 'nama_mk': 'TEKNOLOGI IMMERSIVE'}])
    def test_official_name_takes_precedence_over_alias(self, read):
        lookup = resolve_schedule_course('Kapan praktikum teknologi immersive', SCHEMA)
        self.assertEqual(lookup.course['kode_mk'], 'STI3')
        self.assertEqual(lookup.meeting_type, 'praktikum')
        self.assertIsNone(lookup.section)
        read.assert_called_once()

    @patch('schedule.read_db', side_effect=[[], [CATALOG[2]]])
    def test_course_suffixes_stay_distinct(self, read):
        lookup = resolve_schedule_course('jadwal basis data III kelas 1A', SCHEMA)
        self.assertIsNone(lookup.course)
        self.assertEqual(read.call_args.args[1]['search'], 'basis~1 AND "data" AND "iii"')

    @patch('schedule.read_db', side_effect=[[], [COURSE, {'kode_mk': 'STI3', 'nama_mk': 'TEKNOLOGI IMERSIVA'}]])
    def test_ambiguous_typos_are_not_guessed(self, _):
        lookup = resolve_schedule_course('jadwal teknologi imersive kelas 7A', SCHEMA)
        self.assertIsNone(lookup.course)
        self.assertEqual(len(lookup.candidates), 2)

    @patch('schedule.read_db', return_value=[])
    def test_unknown_code_does_not_use_fulltext(self, read):
        lookup = resolve_schedule_course('jadwal STI9999999 kelas 7A', SCHEMA)
        self.assertIsNone(lookup.course)
        self.assertFalse(lookup.candidates)
        read.assert_called_once()

    @patch('schedule.read_db')
    def test_missing_index_is_reported(self, read):
        read.side_effect = [[], ClientError()]
        with (
            patch.object(ClientError, 'code', new_callable=PropertyMock,
                         return_value='Neo.ClientError.Procedure.ProcedureCallFailed'),
            patch.object(ClientError, 'message', new_callable=PropertyMock,
                         return_value='There is no such fulltext schema index: matakuliahIndex'),
            self.assertRaisesRegex(PublicError, 'matakuliahIndex') as ctx,
        ):
            resolve_schedule_course('jadwal kalklus kelas 1A', SCHEMA)
        self.assertEqual(ctx.exception.status, 503)

    @patch('schedule.read_db')
    def test_different_intent_or_schema_skips_catalog(self, lookup):
        self.assertIsNone(resolve_schedule_course('apa materi teknologi imersif?', SCHEMA))
        self.assertIsNone(resolve_schedule_course('jadwal teknologi imersif kelas 7A hari Senin', SCHEMA))
        self.assertIsNone(resolve_schedule_course('jadwal kelas 7A hari Senin', SCHEMA))
        self.assertIsNone(resolve_schedule_course('jadwal praktikum kelas 7A', SCHEMA))
        self.assertIsNone(resolve_schedule_course('jadwal teknologi imersif kelas 7', SCHEMA))
        self.assertIsNone(resolve_schedule_course('jadwal praktikum hari ini', SCHEMA))
        self.assertIsNone(resolve_schedule_course('jadwal dosen Panji', SCHEMA))
        self.assertIsNone(resolve_schedule_course('jadwal teknologi imersif kelas 7A', {'relationships': []}))
        lookup.assert_not_called()


class ClassSchedulePipelineTest(unittest.TestCase):
    def setUp(self):
        self._patch('app.inspect_schema', return_value=SCHEMA)
        for name in ('generate_cypher', 'execute_generated', 'search_vectors', 'answer_question'):
            self._patch(f'app.{name}', side_effect=AssertionError(f'Unexpected GraphRAG call: {name}'))
        self.read = self._patch('schedule.read_db')
        self.client = app.test_client()

    def _patch(self, target, **kwargs):
        patcher = patch(target, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_same_class_day_query_for_json_and_stream(self):
        rows = [GRAPH_DB_7B, PRACTICUM_7B, THEORY_7B]
        self.read.return_value = rows
        body = {'question': 'Jadwal kuliah kelas 7B hari Senin'}
        response = self.client.post('/api/ask', json=body)
        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        events = self.client.post('/api/ask_stream', json=body).get_data(as_text=True).splitlines()
        final_event = json.loads(events[-1])
        self.assertEqual(final_event, {'type': 'result', 'data': result})
        self.assertEqual(self.read.call_count, 2)
        self.assertEqual(self.read.call_args_list[0], self.read.call_args_list[1])
        query, params = self.read.call_args.args
        self.assertEqual(params, {'kelas': '7B', 'hari': 'Senin'})
        self.assertIn('k.nama_kelas = $kelas AND j.hari = $hari', query)
        self.assertNotIn('m.kode_mk =', query)
        self.assertEqual(result['result_count'], 3)
        self.assertEqual(result['evidence'], rows)
        self.assertEqual(result['vector_evidence'], [])
        self.assertIn('Jadwal **kelas 7B hari Senin**', result['answer'])
        self.assertIn('| Mata kuliah |', result['answer'])
        self.assertIn('| BASIS DATA GRAF | Teori | Senin | 08:45–10:25 |', result['answer'])
        self.assertIn('| TEKNOLOGI IMERSIF | Praktikum | Senin | 10:30–12:10 |', result['answer'])
        for key in ('cypher', 'visual_cypher'):
            self.assertIn('k.nama_kelas = "7B" AND j.hari = "Senin"', result[key])

    def test_empty_schedule_names_the_requested_class_and_day(self):
        self.read.return_value = []
        result = self.client.post('/api/ask', json={'question': 'jadwal kelas 7B hari Sabtu'}).get_json()
        self.assertEqual(self.read.call_args.args[1], {'kelas': '7B', 'hari': 'Sabtu'})
        self.assertEqual(result['result_count'], 0)
        self.assertEqual(result['vector_evidence'], [])
        self.assertEqual(result['answer'], 'Neo4j tidak mengembalikan jadwal untuk **kelas 7B hari Sabtu**.')

    def test_class_without_day_uses_only_class_and_optional_meeting_type(self):
        self.read.return_value = [PRACTICUM_7B]
        result = self.client.post('/api/ask', json={'question': 'jadwal praktikum kelas 7B'}).get_json()
        query, params = self.read.call_args.args
        self.assertEqual(params, {'kelas': '7B', 'tipe_pertemuan': 'praktikum'})
        self.assertNotIn('j.hari =', query)
        self.assertEqual(result['evidence'], [PRACTICUM_7B])


class SchedulePipelineTest(unittest.TestCase):
    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('schedule.read_db')
    @patch('app.search_vectors', side_effect=AssertionError('Schedule should not depend on Vector Search'))
    @patch('app.generate_cypher', side_effect=AssertionError('Schedule should not depend on Text2Cypher'))
    def test_course_schedule_without_class_and_with_optional_type(self, _, __, read, ___):
        for question, course_hits, rows, filters in (
            ('Kapan praktikum teknologi immersive', [[], [COURSE]], [PRACTICUM_7B, ROW], {'tipe_pertemuan': 'praktikum'}),
            ('Kapan jadwal teknologi immersive', [[], [COURSE]], [PRACTICUM_7B, ROW, THEORY_7A], {}),
            ('Kapan jadwal teknologi imersif', [[COURSE]], [PRACTICUM_7B, ROW, THEORY_7A], {}),
            ('Jadwal teori teknologi immersive kelas 7A', [[], [COURSE]], [THEORY_7A],
             {'kelas': '7A', 'tipe_pertemuan': 'teori'}),
        ):
            with self.subTest(question=question), app.test_client() as client:
                read.side_effect = [*course_hits, rows]
                response = client.post('/api/ask', json={'question': question})
                self.assertEqual(response.status_code, 200)
                result = response.get_json()
                query, params = read.call_args.args
                self.assertEqual(params, {'kode_mk': COURSE['kode_mk'], **filters})
                self.assertEqual('k.nama_kelas = $kelas' in query, 'kelas' in filters)
                self.assertEqual('toLower(j.tipe_pertemuan) = $tipe_pertemuan' in query, 'tipe_pertemuan' in filters)
                self.assertEqual(result['evidence'], rows)
                self.assertEqual(result['vector_evidence'], [])
                self.assertIn('| Kelas | Jenis |', result['answer'])
                for row in rows:
                    self.assertIn(f"| {row['kelas']} | {row['tipe_pertemuan']} |", result['answer'])
                for cypher in (result['cypher'], result['visual_cypher']):
                    self.assertNotIn('$', cypher)
                    self.assertIn('m.kode_mk = "STI2547176"', cypher)
                    if 'tipe_pertemuan' in filters:
                        self.assertIn(f"toLower(j.tipe_pertemuan) = \"{filters['tipe_pertemuan']}\"", cypher)

    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('schedule.read_db', side_effect=[[], [COURSE], [ROW]])
    @patch('app.search_vectors', side_effect=AssertionError('Schedule should not depend on vector search'))
    @patch('app.generate_cypher', side_effect=AssertionError('Schedule should not depend on Text2Cypher'))
    def test_stream_uses_graph_evidence(self, _, __, read, ___):
        with app.test_client() as client:
            response = client.post('/api/ask_stream', json={'question': 'kapan jadwal teknologi imersive kelas 7A'})
            events = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
        self.assertEqual(events[-1]['type'], 'result', events[-1])
        result = events[-1]['data']
        query, params = read.call_args.args
        self.assertIn('k.nama_kelas = $kelas', query)
        self.assertEqual(params, {'kode_mk': 'STI2547176', 'kelas': '7A'})
        self.assertEqual(result['evidence'], [ROW])
        self.assertEqual(result['result_count'], 1)
        self.assertEqual(result['vector_evidence'], [])
        self.assertIn('13:00–14:40', result['answer'])
        self.assertIn('Computer System LAB (TEKNIK C)', result['answer'])
        self.assertIn('k.nama_kelas = "7A"', result['visual_cypher'])
        self.assertNotIn('$kelas', result['cypher'])

    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('schedule.read_db', side_effect=[[], [COURSE], []])
    def test_no_schedule_does_not_borrow_another_class(self, read, _):
        with app.test_client() as client:
            result = client.post('/api/ask', json={'question': 'jadwal teknologi imersive kelas 9A'}).get_json()
        self.assertEqual(read.call_args.args[1]['kelas'], '9A')
        self.assertEqual(result['evidence'], [])
        self.assertEqual(result['vector_evidence'], [])
        self.assertIn('Neo4j tidak mengembalikan jadwal', result['answer'])

    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('schedule.read_db', side_effect=[[], CATALOG[1:], [], []])
    @patch('app.generate_cypher', side_effect=AssertionError('Do not guess a course with Text2Cypher'))
    def test_ambiguity_returns_choices_and_no_schedule_or_graph(self, _, read, __):
        with app.test_client() as client:
            result = client.post('/api/ask', json={'question': 'jadwal basis data kelas 7A'}).get_json()
            missing = client.post('/api/ask', json={'question': 'jadwal xyz kelas 7A'}).get_json()
        self.assertIn('Mata kuliah mana yang dimaksud', result['answer'])
        self.assertIn('BASIS DATA II', result['answer'])
        self.assertEqual(result['cypher'], '')
        self.assertEqual(result['visual_cypher'], '')
        self.assertEqual(result['evidence'], [])
        self.assertIn('Nama mata kuliahnya belum ditemukan', missing['answer'])
        self.assertNotIn('jadwal tidak ada', missing['answer'].lower())
        self.assertEqual(read.call_count, 4)

    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('schedule.read_db', side_effect=[[], CATALOG[1:]])
    @patch('app.generate_cypher', side_effect=AssertionError('Do not guess a course with Text2Cypher'))
    def test_clarification_without_class_keeps_meeting_type(self, _, read, __):
        with app.test_client() as client:
            result = client.post('/api/ask', json={'question': 'Kapan praktikum basis data'}).get_json()
        self.assertIn('Mata kuliah mana yang dimaksud?', result['answer'])
        self.assertIn('`jadwal praktikum STI1`', result['answer'])
        self.assertFalse(result['evidence'])
        self.assertFalse(result['visual_cypher'])
        self.assertEqual(read.call_count, 2)

    @patch('app.inspect_schema', return_value=SCHEMA)
    @patch('app.generate_cypher', return_value='MATCH (m:Matakuliah) RETURN m.nama_mk')
    @patch('app.execute_generated', return_value=[{'materi': 'Realitas virtual'}])
    @patch('app.search_vectors', return_value=[])
    @patch('app.answer_question', return_value='Jawaban GraphRAG')
    def test_rps_question_still_uses_graphrag(self, _, vectors, __, generate, ___):
        question = 'apa materi teknologi imersif?'
        with app.test_client() as client:
            result = client.post('/api/ask', json={'question': question}).get_json()
        generate.assert_called_once_with(question, SCHEMA, correction=None, provider='groq')
        vectors.assert_called_once_with(question)
        self.assertEqual(result['answer'], 'Jawaban GraphRAG')


if __name__ == '__main__':
    unittest.main()