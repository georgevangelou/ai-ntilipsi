import unittest
from types import SimpleNamespace
from unittest.mock import patch

from action_processor import ActionProcessor, ActionResponseError
from assistant import Assistant
from chat_history import ChatHistory
from ollama_client import OllamaClient


class _AsyncStream:
    def __init__(self, chunks):
        self.chunks = chunks

    def __aiter__(self):
        async def iterate():
            for chunk in self.chunks:
                yield SimpleNamespace(message=SimpleNamespace(**chunk))

        return iterate()


class _FakeOllamaClient:
    def __init__(self):
        self.calls = []
        self.responses = [
            _AsyncStream([{"thinking": "thinking only", "content": ""}]),
            _AsyncStream([{"thinking": "", "content": '{"message":"","actions":[]}'}]),
        ]

    async def show(self, **kwargs):
        self.shown_model = kwargs["model"]
        return {"capabilities": ["thinking"]}

    async def chat(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


class _FakeStatus:
    def __init__(self, *args, **kwargs):
        self.options = args, kwargs

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def update(self, _):
        pass


class _FakeActionProcessor:
    def __init__(self):
        self.last_process = None

    @staticmethod
    def parse_response(response):
        return ActionProcessor.parse_response(response)

    async def process(self, response, bypass_permissions):
        self.last_process = response, bypass_permissions
        return []


class ResponseRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_thinking_only_stream_retries_without_thinking(self):
        client = _FakeOllamaClient()
        with patch("ollama_client.ollama.AsyncClient", return_value=client):
            chunks = [
                chunk
                async for chunk in OllamaClient.chat_stream(
                    "test-model", [], is_thinking_allowed=True
                )
            ]

        self.assertEqual([call["think"] for call in client.calls], [True, False])
        self.assertIn(('{"message":"","actions":[]}', False), chunks)

    async def test_invalid_json_retries_once_without_saving_bad_response(self):
        assistant = Assistant.__new__(Assistant)
        assistant.model = "test-model"
        assistant.is_thinking_allowed = True
        assistant.bypass_permissions = False
        assistant.history = ChatHistory(token_limit=1000)
        assistant.history.add_message("system", "system prompt")
        assistant.history.add_message("user", "request")
        assistant.action_processor = _FakeActionProcessor()
        assistant._save_history = lambda: None
        requests = []
        request_settings = []
        outputs = iter([
            '{"message":',
            '{"message":"recovered","actions":[]}',
        ])

        def fake_chat_stream(model, messages, is_thinking_allowed):
            requests.append(messages)
            request_settings.append((model, is_thinking_allowed))

            async def stream():
                yield next(outputs), False

            return stream()

        with patch(
            "assistant.OllamaClient.chat_stream", side_effect=fake_chat_stream
        ), patch("assistant.Status", _FakeStatus):
            result = await assistant.run_agent_request(attach_system_prompt=True)

        self.assertEqual(result, "completed")
        self.assertEqual(len(requests), 2)
        self.assertEqual(
            request_settings, [("test-model", True), ("test-model", True)]
        )
        self.assertEqual(requests[1][-2]["content"], '{"message":')
        self.assertIn("failed validation", requests[1][-1]["content"])
        self.assertEqual(
            [message["content"] for message in assistant.history.history],
            ["system prompt", "request", '{"message":"recovered","actions":[]}'],
        )

    def test_json_error_reports_location(self):
        with self.assertRaises(ActionResponseError) as raised:
            ActionProcessor.parse_response('{"message":')

        self.assertIn("line 1, column 12", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
