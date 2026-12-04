from copy import deepcopy
import json
import tempfile
import unittest

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import load_config


class ChatApiTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        config = deepcopy(load_config())
        config['application']['storage_path'] = self.directory.name
        config['application']['vector_storage_path'] = f'{self.directory.name}/vectors'
        self.client = TestClient(create_app(config))

    def tearDown(self):
        self.directory.cleanup()

    def test_calculation_chat_history_and_owner_isolation(self):
        first_headers = self._login('first@example.com')
        second_headers = self._login('second@example.com')
        response = self.client.post(
            '/api/conversations/chat', headers=first_headers,
            json={'question': 'Tinh toan', 'calculation_expression': '(25 + 5) * 10%'},
        )
        conversation_id = response.json()['conversation']['id']
        history = self.client.get(f'/api/conversations/{conversation_id}', headers=first_headers)
        forbidden = self.client.get(f'/api/conversations/{conversation_id}', headers=second_headers)
        deletion = self.client.delete(f'/api/conversations/{conversation_id}', headers=first_headers)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['assistant_message']['content'], 'Kết quả số học đã xác minh: 3')
        self.assertEqual(len(history.json()['messages']), 2)
        self.assertEqual(forbidden.status_code, 404)
        self.assertEqual(deletion.status_code, 204)

    def test_utf8_request_response_and_persistence_round_trip(self):
        headers = self._login('utf8@example.com')
        payload = {'question': 'Tính điểm tiếng Việt', 'calculation_expression': '10 + 2.5'}
        response = self.client.post(
            '/api/conversations/chat',
            headers={**headers, 'Content-Type': 'application/json; charset=utf-8'},
            content=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        )
        conversation_id = response.json()['conversation']['id']
        history = self.client.get(f'/api/conversations/{conversation_id}', headers=headers)

        self.assertEqual(response.status_code, 200)
        self.assertIn('Kết quả số học đã xác minh: 12.5', response.content.decode('utf-8'))
        self.assertEqual(history.json()['messages'][0]['content'], 'Tính điểm tiếng Việt')

    def _login(self, email: str) -> dict[str, str]:
        password = 'secure-pass-123'
        self.client.post('/api/auth/register', json={'email': email, 'password': password})
        response = self.client.post('/api/auth/login', json={'email': email, 'password': password})
        return {'Authorization': f"Bearer {response.json()['access_token']}"}
