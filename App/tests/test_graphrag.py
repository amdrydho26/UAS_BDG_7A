import json
import unittest
from unittest.mock import call, patch

from neo4j.exceptions import CypherSyntaxError, ServiceUnavailable

from app import app
from core import PublicError, evidence_preview, generate_cypher


SCHEMA = {'nodes': [], 'relationships': []}
QUESTION = 'Berapa sesi praktikum kelas 7B hari Senin?'
FIRST = 'MATCH (j:Jadwal) WHERE j.day = "Senin" RETURN j.hari AS hari'
REPAIR = 'MATCH (j:Jadwal) WHERE j.hari = "Senin" RETURN j.hari AS hari'
VECTOR_ROW = {'kode_mk': 'STI1', 'nama_mk': 'Basis Data Graf', 'teks': 'Pemodelan graf'}


class GraphRAGTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        for name in ('inspect_schema', 'generate_cypher', 'execute_generated', 'search_vectors', 'answer_question'):
            patcher = patch(f'app.{name}')
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.inspect_schema.return_value = SCHEMA
        self.generate_cypher.return_value = FIRST
        self.execute_generated.return_value = []
        self.search_vectors.return_value = []
        self.answer_question.return_value = 'Ringkasan dari bukti.'

    def ask(self, question=QUESTION, stream=False):
        result = self.client.post('/api/ask_stream' if stream else '/api/ask', json={'question': question})
        self.assertEqual(result.status_code, 200)
        if stream:
            events = [json.loads(line) for line in result.get_data(as_text=True).splitlines()]
            self.assertEqual(events[-1]['type'], 'result')
            self.assertEqual([e['id'] for e in events[:-1]], [1, 1, 2, 2, 3, 3, 4, 4])
            return events[-1]['data']
        return result.json

    def test_empty_result_is_repaired_with_the_original_question_and_query(self):
        self.generate_cypher.side_effect = [FIRST, REPAIR]
        self.execute_generated.side_effect = [[], [{'hari': 'Senin'}]]
        data = self.ask(stream=True)
        self.assertEqual(data['cypher'], REPAIR)
        self.assertEqual(data['provider'], 'groq')
        self.assertEqual(data['evidence'], [{'hari': 'Senin'}])
        self.assertEqual(self.execute_generated.call_args_list, [call(FIRST), call(REPAIR)])
        retry = self.generate_cypher.call_args
        self.assertEqual(retry.args, (QUESTION, SCHEMA))
        self.assertIn(FIRST, retry.kwargs['correction'])

    def test_null_is_not_evidence_and_same_query_is_not_reexecuted(self):
        self.execute_generated.return_value = [{'hari': None}]
        data = self.ask()
        self.assertEqual(self.generate_cypher.call_count, 2)
        self.execute_generated.assert_called_once_with(FIRST)
        self.answer_question.assert_not_called()
        self.assertIn('Tidak ada bukti', data['answer'])

    def test_zero_is_evidence_and_vector_failure_does_not_discard_it(self):
        self.execute_generated.return_value = [{'jumlah': 0}]
        self.search_vectors.side_effect = RuntimeError('index offline')
        with self.assertLogs(app.logger, level='WARNING'):
            data = self.ask()
        self.generate_cypher.assert_called_once_with(QUESTION, SCHEMA, correction=None, provider='groq')
        self.answer_question.assert_called_once_with(QUESTION, FIRST, [{'jumlah': 0}], [], provider='groq')
        self.assertIn('Ringkasan dari bukti.', data['answer'])
        self.assertIn('semantik RPS tidak tersedia', data['answer'])

    def test_validation_failure_can_be_repaired(self):
        self.generate_cypher.side_effect = [PublicError('Query harus memiliki RETURN.', 422), REPAIR]
        self.execute_generated.return_value = [{'ruangan': 'LAB'}]
        data = self.ask('Ruang apa yang kosong hari Senin jam 13:00?')
        self.execute_generated.assert_called_once_with(REPAIR)
        self.assertEqual(data['cypher'], REPAIR)

    def test_statement_error_can_be_repaired(self):
        with patch.object(CypherSyntaxError, 'code', 'Neo.ClientError.Statement.SyntaxError'):
            self._assert_statement_error_repaired()

    def _assert_statement_error_repaired(self):
        self.generate_cypher.side_effect = [FIRST, REPAIR]
        self.execute_generated.side_effect = [CypherSyntaxError('Invalid input'), [{'total_sks': 20}]]
        data = self.ask('Berapa subtotal SKS semester 2?')
        self.assertEqual(data['cypher'], REPAIR)
        self.assertEqual(data['warnings'], [])
        self.assertIn('Neo.ClientError.Statement.SyntaxError', self.generate_cypher.call_args.kwargs['correction'])

    def test_driver_outage_is_not_retried_or_reported_as_no_data(self):
        self.execute_generated.side_effect = ServiceUnavailable('unreachable')
        data = self.ask()
        self.generate_cypher.assert_called_once()
        self.assertEqual(data['cypher'], '')
        self.assertIn('graf sedang tidak tersedia', data['answer'])

    def test_semantic_evidence_is_available_after_no_usable_cypher(self):
        self.generate_cypher.side_effect = [PublicError('Query invalid.', 422), None]
        self.search_vectors.return_value = [VECTOR_ROW]
        question = 'Mata kuliah apa yang membahas pemodelan graf?'
        data = self.ask(question, stream=True)
        self.execute_generated.assert_not_called()
        self.answer_question.assert_called_once_with(question, '', [], [VECTOR_ROW], provider='groq')
        self.assertEqual(data['vector_evidence'], [VECTOR_ROW])
        self.assertIn('STI1', data['visual_cypher'])

    def test_summary_outage_preserves_evidence(self):
        self.execute_generated.return_value = [{'total_sks': 20}]
        self.answer_question.side_effect = PublicError('Groq offline.', 502)
        data = self.ask('Berapa subtotal SKS semester 2?')
        self.assertIn('Data mentah', data['answer'])
        self.assertEqual(data['evidence'], [{'total_sks': 20}])

    def test_summary_outage_without_graph_points_to_semantic_panel(self):
        self.generate_cypher.side_effect = PublicError('Groq HTTP 429.', 503)
        self.search_vectors.return_value = [VECTOR_ROW]
        self.answer_question.side_effect = PublicError('Groq HTTP 429.', 503)
        data = self.ask('Di mata kuliah mana saya bisa belajar pemodelan graf?')
        self.assertIn('Konteks semantik', data['answer'])
        self.assertNotIn('Tidak ada bukti', data['answer'])
        self.assertEqual(data['vector_evidence'], [VECTOR_ROW])
        self.assertEqual(len(data['warnings']), 2)

    def test_invalid_body_types_get_400_from_both_endpoints(self):
        for endpoint in ('/api/ask', '/api/ask_stream'):
            for payload in ([1], {'question': 42}, {'question': []},
                            {'question': QUESTION, 'provider': 'unknown'},
                            {'question': QUESTION, 'provider': []}):
                with self.subTest(endpoint=endpoint, payload=payload):
                    self.assertEqual(self.client.post(endpoint, json=payload).status_code, 400)
        self.inspect_schema.assert_not_called()


class CoreAnswerTest(unittest.TestCase):
    def test_evidence_budget_preserves_json_and_reports_truncation(self):
        preview, summary = evidence_preview([{'a': 0}, {'b': 'long' * 10}], 17).splitlines()
        self.assertEqual(json.loads(preview), [{'a': 0}])
        self.assertIn('1 dari 2', summary)

    @patch('core.chat', return_value='NO_QUERY')
    def test_generator_can_decline_unrelated_questions(self, _):
        self.assertIsNone(generate_cypher('Berapa populasi Mars?', SCHEMA))