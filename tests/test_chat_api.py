from copy import deepcopy
import json
import tempfile
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, ValidationError

from src.api.app import create_app
from src.config import load_config


class ChatApiTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        config = deepcopy(load_config())
        config['application']['storage_path'] = self.directory.name
        config['application']['vector_storage_path'] = f'{self.directory.name}/vectors'
        self.app = create_app(config)
        self.client = TestClient(self.app)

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

    def test_rename_persists_and_rejects_other_owner_or_deleted_conversation(self):
        owner = self._login('rename-owner@example.com')
        other = self._login('rename-other@example.com')
        created = self.client.post('/api/conversations/chat', headers=owner, json={
            'question': 'Tính 1 + 1', 'calculation_expression': '1 + 1',
        })
        conversation_id = created.json()['conversation']['id']
        path = f'/api/conversations/{conversation_id}'
        preflight = self.client.options(path, headers={
            'Origin': 'http://127.0.0.1:5173',
            'Access-Control-Request-Method': 'PATCH',
            'Access-Control-Request-Headers': 'authorization,content-type',
        })
        self.assertEqual(preflight.status_code, 200)
        self.assertIn('PATCH', preflight.headers['access-control-allow-methods'])
        self.assertEqual(self.client.patch(path, headers=other, json={'title': 'Tên khác'}).status_code, 404)
        self.assertEqual(self.client.patch(path, headers=owner, json={'title': '   '}).status_code, 400)
        renamed = self.client.patch(path, headers=owner, json={'title': '  Bài học mới  '})
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()['title'], 'Bài học mới')
        self.assertEqual(self.client.get(path, headers=owner).json()['conversation']['title'], 'Bài học mới')
        self.assertEqual(self.client.delete(path, headers=other).status_code, 404)
        self.assertEqual(self.client.delete(path, headers=owner).status_code, 204)
        self.assertEqual(self.client.patch(path, headers=owner, json={'title': 'Sau xóa'}).status_code, 404)

    def test_qdrant_schema_error_is_redacted_and_correlated(self):
        class StrictPayload(BaseModel):
            model_config = ConfigDict(extra="forbid")

        with self.assertRaises(ValidationError) as raised:
            StrictPayload.model_validate({"memory": "private diagnostic"})

        service = Mock()
        service.ask.side_effect = raised.exception
        self.app.state.chat_service = service
        headers = self._login("qdrant-error@example.com")

        response = self.client.post(
            "/api/conversations/chat",
            headers=headers,
            json={"question": "Tìm thông tin", "document_ids": ["doc-id"]},
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json(),
            {"detail": "Dịch vụ truy xuất tạm thời không khả dụng."},
        )
        self.assertRegex(response.headers["x-request-id"], r"^[0-9a-f]{32}$")
        self.assertNotIn("memory", response.text)
        self.assertNotIn("private diagnostic", response.text)

    def _login(self, email: str) -> dict[str, str]:
        password = 'secure-pass-123'
        self.client.post('/api/auth/register', json={'email': email, 'password': password})
        response = self.client.post('/api/auth/login', json={'email': email, 'password': password})
        return {'Authorization': f"Bearer {response.json()['access_token']}"}
