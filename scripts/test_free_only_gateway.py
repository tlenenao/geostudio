import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import repo_orchestrator as runtime
from scripts.free_only_gateway import FreeOnlyGateway
from scripts.provider_catalog import ModelRecord


class _Response:
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return json.dumps({
            "choices": [{"message": {"content": '{"findings": []}'}}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 12},
        }).encode()


class FreeOnlyGatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gateway = FreeOnlyGateway(runtime.load_config(), state_dir=Path(self.tmp.name))
        self.record = ModelRecord(
            provider_id="groq",
            model_id="openai/gpt-oss-20b",
            context_length=131072,
            max_output_tokens=4096,
            capabilities={"chat": True},
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_free_plan_model_is_reserved_called_and_settled(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[self.record]):
                with patch("scripts.free_only_gateway.urllib.request.urlopen", return_value=_Response()) as request:
                    usage = runtime.Usage()
                    completion = self.gateway.complete(
                        "bug_hunter",
                        [{"role": "user", "content": "Return JSON only"}],
                        runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                       max_completion_tokens=2000, max_total_tokens=12000),
                        usage,
                    )
        self.assertEqual(completion.provider, "groq")
        self.assertEqual(completion.model, "openai/gpt-oss-20b")
        self.assertEqual(usage.calls, 1)
        self.assertEqual(usage.prompt_tokens, 120)
        self.assertEqual(usage.completion_tokens, 12)
        self.assertEqual(usage.events[0]["status"], "success")
        self.assertEqual(request.call_count, 1)
        self.assertEqual(
            self.gateway.quotas.usage("groq:account")["rpm"]["used"], 1
        )
        self.assertEqual(
            self.gateway.quotas.usage("groq:openai/gpt-oss-20b")["tpm"]["used"], 132
        )

    def test_unknown_provider_or_model_never_reaches_inference_endpoint(self):
        other = ModelRecord(
            provider_id="gemini", model_id="unverified-model",
            context_length=131072, max_output_tokens=4096,
            capabilities={"chat": True},
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            with patch("scripts.free_only_gateway.discover_openai_compatible", return_value=[other]):
                with patch("scripts.free_only_gateway.urllib.request.urlopen") as request:
                    with self.assertRaisesRegex(RuntimeError, "no verified free model"):
                        self.gateway.complete(
                            "bug_hunter",
                            [{"role": "user", "content": "Return JSON only"}],
                            runtime.Budget(max_calls=2, max_prompt_tokens=10000,
                                           max_completion_tokens=2000, max_total_tokens=12000),
                            runtime.Usage(),
                        )
                    request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
