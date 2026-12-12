import json
import os
import unittest
from unittest.mock import patch

import httpx

from app import app
from core import AGNES_MODEL, MODEL, PublicError, chat


SCHEMA = {'nodes': [], 'relationships': []}
QUESTION = 'Apa materi minggu ke-3 Basis Data Graf?'
KEY = 'agnes-test-secret'
MESSAGES = [{'role': 'user', 'content': QUESTION}]


class AgnesTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'AGNES_API_KEY': KEY})
        env.start()
        self.addCleanup(env.stop)

    def mock_agnes(self, status, *bodies):
        self.requests = []
        responses = iter(bodies)

        def respond(request):
            self.requests.append(request)
            return httpx.Response(status, json=next(responses))

        client = httpx.Client(transport=httpx.MockTransport(respond))
        self.addCleanup(client.close)
        return patch('core.httpx.post', side_effect=client.post)

    def test_selected_provider_handles_generation_repair_and_summary(self):
        first = 'MATCH (p:Pertemuan) WHERE p.minggu_ke = 3 RETURN p.materi AS materi'
        repaired = 'MATCH (p:Pertemuan {minggu_ke: 3}) RETURN p.materi AS materi'
        rows = [{'materi': 'Graph Data Modeling'}]
        bodies = [{'choices': [{'message': {'content': text}}]}
                  for text in (first, repaired, ' Graph Data Modeling. ')]

        for path in ('/api/ask', '/api/ask_stream'):
            with self.subTest(path=path), self.mock_agnes(200, *bodies), \
                    patch('core._call_groq') as groq, patch('app.inspect_schema', return_value=SCHEMA), \
                    patch('app.execute_generated', side_effect=[[], rows]), patch('app.search_vectors', return_value=[]):
                response = app.test_client().post(path, json={'question': QUESTION, 'provider': 'agnes'})
                self.assertEqual(response.status_code, 200)
                data = response.get_json() if path == '/api/ask' else json.loads(
                    response.get_data(as_text=True).splitlines()[-1])['data']
                self.assertEqual(data['answer'], 'Graph Data Modeling.')
                self.assertEqual(data['provider'], 'agnes')
                self.assertEqual(data['model'], AGNES_MODEL)
                self.assertEqual(data['evidence'], rows)
                self.assertEqual(data['warnings'], [])
                self.assertNotIn(KEY, response.get_data(as_text=True))
                self.assertEqual(len(self.requests), 3)
                for request, tokens in zip(self.requests, (900, 900, 1300)):
                    self.assertEqual(request.method, 'POST')
                    self.assertEqual(str(request.url), 'https://apihub.agnes-ai.com/v1/chat/completions')
                    self.assertEqual(request.headers['Authorization'], f'Bearer {KEY}')
                    payload = json.loads(request.content)
                    self.assertEqual(payload['model'], 'agnes-3.0-flash')
                    self.assertEqual(payload['max_tokens'], tokens)
                    self.assertFalse(payload['stream'])
                    self.assertNotIn('reasoning_effort', payload)
                groq.assert_not_called()

    def test_agnes_failure_does_not_retry_or_expose_key(self):
        for status, public_status in ((401, 502), (403, 502), (429, 503), (500, 502)):
            with self.subTest(status=status), self.mock_agnes(status, {'error': KEY}), \
                    patch('core._call_groq') as groq:
                with self.assertRaisesRegex(PublicError, f'Agnes HTTP {status}') as error:
                    chat(MESSAGES, provider='agnes')
                self.assertEqual(error.exception.status, public_status)
                self.assertNotIn(KEY, str(error.exception))
                self.assertEqual(len(self.requests), 1)
                groq.assert_not_called()

    def test_agnes_rejects_empty_completion(self):
        with self.mock_agnes(200, {'choices': [{'message': {'content': None}}]}):
            with self.assertRaisesRegex(PublicError, 'Agnes tidak mengembalikan teks'):
                chat(MESSAGES, provider='agnes')

    def test_missing_key_has_actionable_error_and_sends_no_request(self):
        with patch.dict(os.environ, {'AGNES_API_KEY': ' '}), patch('core.httpx.post') as post:
            with self.assertRaisesRegex(PublicError, 'AGNES_API_KEY') as error:
                chat(MESSAGES, provider='agnes')
            self.assertEqual(error.exception.status, 503)
            post.assert_not_called()

    def test_status_reports_configuration_without_requesting_agnes(self):
        with patch('app.get_driver'), patch('app.inspect_schema', return_value=SCHEMA), \
                patch('app.read_db', return_value=[]), patch('app.cache_status', return_value={}), \
                patch('app.check_groq_status', return_value={'ready': True, 'error': ''}), \
                patch('core.httpx.post') as post:
            response = app.test_client().get('/api/status')
            data = response.get_json()
            self.assertTrue(data['groq_ready'])
            self.assertTrue(data['agnes_configured'])
            self.assertEqual(data['models'], {'groq': MODEL, 'agnes': AGNES_MODEL})
            self.assertNotIn(KEY, response.get_data(as_text=True))
            post.assert_not_called()