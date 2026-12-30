"""本地 OpenAI 兼容端点适配的离线测试：不连接任何模型服务。"""
import json
import os
from unittest import TestCase
from unittest.mock import patch

from assessment import judge
from assessment.judge import PROMPT_TASK, PROMPT_TASK_REVIEW, endpoint, online_task


class FakeResponse:
    def __init__(self, content):
        self.payload = dict(choices=[dict(message=dict(content=content))],
                            usage=dict(prompt_tokens=10, completion_tokens=20))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode()


def body_of(req):
    return json.loads(req.data.decode())


CONFIG = {"slo": {"services": {}, "global": {}}}


class LocalEndpoint(TestCase):
    def env(self, **values):
        base = {k: v for k, v in os.environ.items()
                if k not in ("CHAOSAUDIT_LLM_BASE_URL", "CHAOSAUDIT_LLM_API_KEY", "CHAOSAUDIT_LLM_TEMPERATURE",
                             "CHAOSAUDIT_LLM_MAX_TOKENS", "CHAOSAUDIT_LLM_ENABLE_THINKING",
                             "CHAOSAUDIT_LLM_TIMEOUT", "DEEPSEEK_API_KEY")}
        base.update(values)
        return patch.dict(os.environ, base, clear=True)

    def test_endpoint_selection(self):
        with self.env(CHAOSAUDIT_LLM_BASE_URL="http://127.0.0.1:8000/v1/",
                      CHAOSAUDIT_LLM_API_KEY="secret"):
            self.assertEqual(endpoint(), ("http://127.0.0.1:8000/v1/chat/completions", "secret", True))
        with self.env(CHAOSAUDIT_LLM_BASE_URL="http://127.0.0.1:1234/v1"):
            self.assertEqual(endpoint(), ("http://127.0.0.1:1234/v1/chat/completions", "local", True))
        with self.env(DEEPSEEK_API_KEY="sk-test"):
            self.assertEqual(endpoint(), ("https://api.deepseek.com/chat/completions", "sk-test", False))

    def test_local_request_body_and_prompt(self):
        seen = []

        def fake_urlopen(req, timeout=None):
            seen.append((req, timeout))
            return FakeResponse(json.dumps(dict(checks=[], level_id=None)))

        with self.env(CHAOSAUDIT_LLM_BASE_URL="http://127.0.0.1:8000/v1"):
            with patch.object(judge, "urlopen", fake_urlopen):
                answer, problems = online_task("qwen3.8-27b", "frontend", [], [], CONFIG, [], prompt=PROMPT_TASK_REVIEW)
        self.assertEqual(answer, dict(checks=[], level_id=None))
        self.assertEqual(problems, [])
        req, timeout = seen[0]
        self.assertEqual(req.full_url, "http://127.0.0.1:8000/v1/chat/completions")
        self.assertEqual(req.get_header("Authorization"), "Bearer local")
        self.assertEqual(timeout, 1200)
        body = body_of(req)
        self.assertEqual(body["model"], "qwen3.8-27b")
        self.assertEqual(body["temperature"], 0.1)
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": True})
        self.assertNotIn("max_tokens", body)
        self.assertEqual(body["messages"][0]["content"], PROMPT_TASK_REVIEW)

    def test_local_overrides(self):
        seen = []

        def fake_urlopen(req, timeout=None):
            seen.append((req, timeout))
            return FakeResponse(json.dumps(dict(checks=[], level_id=None)))

        with self.env(CHAOSAUDIT_LLM_BASE_URL="http://127.0.0.1:11434/v1",
                      CHAOSAUDIT_LLM_TEMPERATURE="0.2", CHAOSAUDIT_LLM_MAX_TOKENS="4096",
                      CHAOSAUDIT_LLM_ENABLE_THINKING="false", CHAOSAUDIT_LLM_TIMEOUT="60"):
            with patch.object(judge, "urlopen", fake_urlopen):
                online_task("qwen3.8-14b", "frontend", [], [], CONFIG, [])
        req, timeout = seen[0]
        body = body_of(req)
        self.assertEqual(body["temperature"], 0.2)
        self.assertEqual(body["max_tokens"], 4096)
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(body["messages"][0]["content"], PROMPT_TASK)
        self.assertEqual(timeout, 60)

    def test_deepseek_request_unchanged(self):
        seen = []

        def fake_urlopen(req, timeout=None):
            seen.append((req, timeout))
            return FakeResponse(json.dumps(dict(checks=[], level_id=None)))

        with self.env(DEEPSEEK_API_KEY="sk-test"):
            with patch.object(judge, "urlopen", fake_urlopen):
                online_task("deepseek-flash", "frontend", [], [], CONFIG, [])
        req, timeout = seen[0]
        body = body_of(req)
        self.assertEqual(req.full_url, "https://api.deepseek.com/chat/completions")
        self.assertEqual(req.get_header("Authorization"), "Bearer sk-test")
        self.assertEqual(body["temperature"], 0)
        self.assertNotIn("chat_template_kwargs", body)
        self.assertEqual(timeout, 180)

    def test_truncated_content_is_format_problem(self):
        def fake_urlopen(req, timeout=None):
            return FakeResponse(None)

        with self.env(CHAOSAUDIT_LLM_BASE_URL="http://127.0.0.1:8000/v1"):
            with patch.object(judge, "urlopen", fake_urlopen):
                answer, problems = online_task("qwen3.8-27b", "frontend", [], [], CONFIG, [])
        self.assertIsNone(answer)
        self.assertEqual(problems, ["输出不是合法 JSON"])
