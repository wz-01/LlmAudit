"""Judge 端点解析的离线测试：默认 DeepSeek 与自定义 OpenAI 兼容端点（本地 vLLM）。"""
import io
import json
import os
from unittest import TestCase
from unittest.mock import patch

from assessment import judge


class EndpointTest(TestCase):
    def test_default_deepseek(self):
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-test"}, clear=False):
            os.environ.pop("CHAOSAUDIT_LLM_BASE_URL", None)
            url, key, custom = judge.endpoint()
        self.assertEqual(url, "https://api.deepseek.com/chat/completions")
        self.assertEqual(key, "sk-test")
        self.assertFalse(custom)

    def test_custom_local_vllm(self):
        env = {"CHAOSAUDIT_LLM_BASE_URL": "http://127.0.0.1:8000/v1/"}
        with patch.dict(os.environ, env, clear=False):
            os.environ.pop("CHAOSAUDIT_LLM_API_KEY", None)
            url, key, custom = judge.endpoint()
        self.assertEqual(url, "http://127.0.0.1:8000/v1/chat/completions")
        self.assertEqual(key, "local")
        self.assertTrue(custom)

    def test_custom_key_override(self):
        env = {"CHAOSAUDIT_LLM_BASE_URL": "http://127.0.0.1:8000/v1",
               "CHAOSAUDIT_LLM_API_KEY": "token-x"}
        with patch.dict(os.environ, env, clear=False):
            url, key, custom = judge.endpoint()
        self.assertEqual(key, "token-x")
        self.assertTrue(custom)

    def test_online_task_posts_to_custom_endpoint(self):
        reply = dict(choices=[dict(message=dict(content=json.dumps(
            dict(checks=[], level_id=None, summary=""))))], usage={})

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.close()

        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["auth"] = req.get_header("Authorization")
            captured["timeout"] = timeout
            return FakeResponse(json.dumps(reply).encode())

        env = {"CHAOSAUDIT_LLM_BASE_URL": "http://127.0.0.1:8000/v1"}
        cfg = dict(slo=dict(services={}, **{"global": {}}))
        with patch.dict(os.environ, env, clear=False), \
                patch.object(judge, "urlopen", fake_urlopen):
            answer, problems = judge.online_task("qwen3.8-27b", "svc", [], [], cfg, [])
        self.assertEqual(captured["url"], "http://127.0.0.1:8000/v1/chat/completions")
        self.assertEqual(captured["auth"], "Bearer local")
        self.assertEqual(captured["timeout"], 1200)
        self.assertEqual(problems, [])
        self.assertEqual(answer["checks"], [])

    def test_none_content_returns_format_problem(self):
        """思考段吃满上下文时 content=None（finish=length），应返回格式问题而非崩溃。"""
        reply = dict(choices=[dict(message=dict(content=None), finish_reason="length")], usage={})

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.close()

        env = {"CHAOSAUDIT_LLM_BASE_URL": "http://127.0.0.1:8000/v1"}
        cfg = dict(slo=dict(services={}, **{"global": {}}))
        with patch.dict(os.environ, env, clear=False), \
                patch.object(judge, "urlopen", lambda req, timeout=None: FakeResponse(json.dumps(reply).encode())):
            answer, problems = judge.online_task("qwen3.8-27b", "svc", [], [], cfg, [])
        self.assertIsNone(answer)
        self.assertEqual(problems, ["输出不是合法 JSON"])