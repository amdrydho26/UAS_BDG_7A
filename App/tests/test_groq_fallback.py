import os
import unittest
from unittest.mock import Mock, call, patch

from groq import AuthenticationError, RateLimitError
from httpx import Request, Response

from core import PublicError, _groq_client, chat, check_groq_status


MESSAGES = [{'role': 'user', 'content': 'Apa materi pertemuan ini?'}]
KEYS = {
    'GROQ_API_KEY': 'test-primary',
    'GROQ_API_KEY_2': 'test-backup-2',
    'GROQ_API_KEY_3': 'test-backup-3',
}


def rate_limit():
    response = Response(429, request=Request('POST', 'https://api.groq.com/'))
    return RateLimitError('Rate limit', response=response, body=None)


class GroqFallbackTest(unittest.TestCase):
    def setUp(self):
        _groq_client.cache_clear()
        self.addCleanup(_groq_client.cache_clear)
        env = patch.dict(os.environ, {**KEYS, 'GROQ_API_KEY_4': 'unused'})
        env.start()
        self.addCleanup(env.stop)
        self.clients = {key: Mock() for key in KEYS.values()}
        for client in self.clients.values():
            client.chat.completions.create.return_value = Mock(choices=[Mock(message=Mock(content=' Jawaban '))])
        factory = patch('core.Groq', side_effect=lambda api_key, **kwargs: self.clients[api_key])
        self.factory = factory.start()
        self.addCleanup(factory.stop)

    def test_primary_success_does_not_use_backups(self):
        self.assertEqual(chat(MESSAGES), 'Jawaban')
        self.factory.assert_called_once_with(api_key='test-primary', timeout=45.0, max_retries=0)

    def test_rate_limits_retry_same_request_up_to_third_key(self):
        primary, second, third = (client.chat.completions.create for client in self.clients.values())
        primary.side_effect = second.side_effect = rate_limit()

        self.assertEqual(chat(MESSAGES, max_tokens=20, temperature=0.2), 'Jawaban')

        self.assertEqual([c.kwargs['api_key'] for c in self.factory.call_args_list], list(KEYS.values()))
        self.assertEqual(primary.call_args_list, third.call_args_list)
        self.assertEqual(second.call_args_list, third.call_args_list)
        third.assert_called_once()
        self.assertEqual(third.call_args.kwargs['messages'], MESSAGES)

    def test_second_key_success_does_not_use_third(self):
        self.clients['test-primary'].chat.completions.create.side_effect = rate_limit()
        self.assertEqual(chat(MESSAGES), 'Jawaban')
        self.clients['test-backup-2'].chat.completions.create.assert_called_once()
        self.clients['test-backup-3'].chat.completions.create.assert_not_called()

    def test_all_three_rate_limited_returns_service_unavailable(self):
        for client in self.clients.values():
            client.chat.completions.create.side_effect = rate_limit()
        with self.assertRaisesRegex(PublicError, 'Groq HTTP 429') as error:
            chat(MESSAGES)
        self.assertEqual(error.exception.status, 503)
        self.assertEqual(self.factory.call_count, 3)
        for client in self.clients.values():
            client.chat.completions.create.assert_called_once()

    def test_blank_and_duplicate_keys_are_skipped(self):
        with patch.dict(os.environ, {'GROQ_API_KEY': ' ', 'GROQ_API_KEY_3': ' test-backup-2 '}):
            self.clients['test-backup-2'].chat.completions.create.side_effect = rate_limit()
            with self.assertRaisesRegex(PublicError, 'Groq HTTP 429'):
                chat(MESSAGES)
        self.assertEqual(self.factory.call_args_list, [call(api_key='test-backup-2', timeout=45.0, max_retries=0)])
        self.clients['test-backup-2'].chat.completions.create.assert_called_once()

    def test_no_keys_returns_configuration_error_without_a_request(self):
        with patch.dict(os.environ, dict.fromkeys(KEYS, '')):
            with self.assertRaisesRegex(PublicError, 'GROQ_API_KEY') as error:
                chat(MESSAGES)
        self.assertEqual(error.exception.status, 503)
        self.factory.assert_not_called()

    def test_authentication_error_does_not_switch_or_expose_key(self):
        response = Response(401, request=Request('POST', 'https://api.groq.com/'))
        self.clients['test-primary'].chat.completions.create.side_effect = AuthenticationError(
            'Invalid key test-primary', response=response, body=None,
        )
        with self.assertRaisesRegex(PublicError, 'Groq HTTP 401') as error:
            chat(MESSAGES)
        self.assertNotIn('test-primary', str(error.exception))
        self.factory.assert_called_once()

    def test_status_check_can_use_backup(self):
        self.clients['test-primary'].models.list.side_effect = rate_limit()
        with patch('core._groq_status_cache', {'at': 0.0, 'ready': False, 'error': ''}):
            self.assertEqual(check_groq_status(force=True), {'ready': True, 'error': ''})
        self.clients['test-backup-2'].models.list.assert_called_once()
        self.clients['test-backup-3'].models.list.assert_not_called()