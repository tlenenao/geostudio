import importlib.util
import json
import unittest
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import urllib.error

SPEC=importlib.util.spec_from_file_location("analyze",Path(__file__).with_name("analyze.py"))
analyze=importlib.util.module_from_spec(SPEC)
sys.modules["analyze"]=analyze
SPEC.loader.exec_module(analyze)

class AnalyzerTests(unittest.TestCase):
    def test_observations_persist_and_deduplicate(self):
        state={"modules":{},"runs":[]}
        first=datetime(2026,12,18,12,0,tzinfo=timezone.utc)
        finding={
            "fingerprint":"a"*20,"title":"Potential issue","path":"src/a.py",
            "line_start":2,"line_end":3,"theme":"dx-ci","commit":"abc",
            "problem":"A concrete problem","fix":"A concrete fix","severity":"medium",
            "confidence":"high","effort":"small","exploration":{"provider":"openrouter"},
            "verification":{"mode":"same-provider","provider":"openrouter"}
        }
        analyze.record_observations(state,[finding],first)
        self.assertEqual(state["observations"][0]["status"],"needs-independent-review")
        second=datetime(2026,12,18,18,0,tzinfo=timezone.utc)
        finding["verification"]={"mode":"independent","provider":"gemini"}
        analyze.record_observations(state,[finding],second)
        self.assertEqual(len(state["observations"]),1)
        self.assertEqual(state["observations"][0]["seen_count"],2)
        self.assertEqual(state["observations"][0]["first_seen"],first.isoformat())
        self.assertEqual(state["observations"][0]["status"],"verified")
        self.assertEqual(state["observations"][0]["verification_provider"],"gemini")

    def test_theme_rotation_is_deterministic(self):
        moment=datetime(2026,12,18,0,0,tzinfo=timezone.utc)
        self.assertEqual(analyze.theme_for(moment),analyze.theme_for(moment))

    def test_fingerprint_is_stable(self):
        a=analyze.fingerprint("src/a.py","bugs","Avoid duplicate requests!")
        b=analyze.fingerprint("src/a.py","bugs","Avoid duplicate requests!")
        self.assertEqual(a,b)
        self.assertEqual(len(a),20)

    def test_changed_module_has_priority(self):
        state={"modules":{"a.py":{"sha":"old","analyzed_at":"2026-01-01"},"b.py":{"sha":"same","analyzed_at":"2026-01-01"}}}
        with patch.object(analyze,"git",side_effect=lambda *x: {"HEAD:a.py":"new","HEAD:b.py":"same"}[x[1]]):
            picked=analyze.choose_module(["b.py","a.py"],state)
        self.assertEqual(picked["path"],"a.py")
        self.assertEqual(picked["reason"],"changed")

    def test_provider_order_and_exhaustion(self):
        ps=[analyze.Provider(n,"https://example.invalid","m","k") for n in ("groq","cerebras","gemini","nvidia","cloudflare","kilo","openrouter")]
        router=analyze.Router(ps)
        self.assertEqual(router.ordered("quick")[0].name,"groq")
        router.exhausted.add("groq")
        self.assertEqual(router.ordered("quick")[0].name,"cerebras")
        self.assertNotIn("groq",[p.name for p in router.ordered("quick")])

    def test_kilo_anonymous_requires_explicit_opt_in(self):
        with patch.dict(analyze.os.environ, {"GITHUB_TOKEN": "", "KILO_API_KEY": ""}, clear=True):
            router=analyze.Router.from_env()
        self.assertNotIn("kilo", [p.name for p in router.providers])
        with patch.dict(analyze.os.environ, {"GITHUB_TOKEN": "", "KILO_API_KEY": "", "ENABLE_KILO_FREE": "true"}, clear=True):
            router=analyze.Router.from_env()
        self.assertIn("kilo", [p.name for p in router.providers])

    def test_ovh_anonymous_provider_requires_explicit_free_opt_in(self):
        with patch.dict(analyze.os.environ, {"ENABLE_OVH_FREE": ""}, clear=True):
            disabled = analyze.Router.from_env()
        self.assertNotIn("ovh", [p.name for p in disabled.providers])
        with patch.dict(analyze.os.environ, {"ENABLE_OVH_FREE": "true"}, clear=True):
            enabled = analyze.Router.from_env()
        ovh = next(p for p in enabled.providers if p.name == "ovh")
        self.assertEqual(ovh.url, "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1")
        self.assertEqual(ovh.model, "gpt-oss-20b")
        self.assertEqual(ovh.key, "")
        self.assertEqual(enabled.ordered("reason")[-1].name, "ovh")

    def test_ovh_request_is_anonymous_without_authorization_header(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return b'{"choices":[{"message":{"content":"{}"}}],"usage":{"completion_tokens":1}}'
        with patch.dict(analyze.os.environ, {"ENABLE_OVH_FREE": "true"}, clear=True):
            router = analyze.Router.from_env()
        router.providers = [p for p in router.providers if p.name == "ovh"]
        captured = {}
        def fake_urlopen(req, timeout):
            captured["url"] = req.full_url
            captured["authorization"] = req.get_header("Authorization")
            captured["body"] = json.loads(req.data)
            return Response()
        with patch.object(analyze.urllib.request, "urlopen", side_effect=fake_urlopen):
            answer, provider, model = router.complete([{"role":"user","content":"{}"}], "reason")
        self.assertEqual((provider, model), ("ovh", "gpt-oss-20b"))
        self.assertEqual(captured["url"], "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions")
        self.assertIsNone(captured["authorization"])
        self.assertEqual(captured["body"]["model"], "gpt-oss-20b")

    def test_ovh_local_rate_limit_caps_two_requests_per_minute_per_model(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit): return b'{"choices":[{"message":{"content":"{}"}}]}'
        with patch.dict(analyze.os.environ, {"ENABLE_OVH_FREE": "true"}, clear=True):
            router = analyze.Router.from_env()
        router.providers = [p for p in router.providers if p.name == "ovh"]
        with patch.object(analyze.urllib.request, "urlopen", side_effect=[Response(), Response()]) as request:
            router.complete([{"role":"user","content":"{}"}], "reason")
            router.complete([{"role":"user","content":"{}"}], "reason")
            with self.assertRaises(RuntimeError):
                router.complete([{"role":"user","content":"{}"}], "reason")
        self.assertEqual(request.call_count, 2)
        self.assertEqual(router.logs[-1]["status"], "rate_limited_local")

    def test_sambanova_requires_optional_free_key(self):
        with patch.dict(analyze.os.environ, {}, clear=True):
            router=analyze.Router.from_env()
        self.assertNotIn("sambanova", [p.name for p in router.providers])
        with patch.dict(analyze.os.environ, {"SAMBANOVA_API_KEY": "test-key"}, clear=True):
            router=analyze.Router.from_env()
        sambanova=next(p for p in router.providers if p.name=="sambanova")
        self.assertEqual(sambanova.url, "https://api.sambanova.ai/v1")
        self.assertEqual(sambanova.model, "gpt-oss-120b")

    def test_ai_horde_anonymous_requires_explicit_free_opt_in(self):
        with patch.dict(analyze.os.environ, {}, clear=True):
            router=analyze.Router.from_env()
        self.assertNotIn("ai_horde", [p.name for p in router.providers])
        with patch.dict(analyze.os.environ, {"ENABLE_AI_HORDE_FREE": "true"}, clear=True):
            router=analyze.Router.from_env()
        horde=next(p for p in router.providers if p.name=="ai_horde")
        self.assertEqual(horde.url, "https://oai.aihorde.net/v1")
        self.assertEqual(horde.key, "")
        self.assertEqual(router.ordered("quick")[-1].name, "ai_horde")

    def test_ai_horde_request_uses_anonymous_key_without_reasoning_field(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, limit):
                return b'{"choices":[{"message":{"content":"{}"}}],"usage":{"completion_tokens":1}}'
        with patch.dict(analyze.os.environ, {"ENABLE_AI_HORDE_FREE": "true"}, clear=True):
            router=analyze.Router.from_env()
        router.providers=[p for p in router.providers if p.name=="ai_horde"]
        captured={}
        def fake_urlopen(req, timeout):
            captured["url"]=req.full_url
            captured["authorization"]=req.get_header("Authorization")
            captured["timeout"]=timeout
            captured["body"]=json.loads(req.data)
            return Response()
        with patch.object(analyze.urllib.request, "urlopen", side_effect=fake_urlopen):
            answer, provider, model=router.complete([{"role":"user","content":"{}"}], "quick")
        self.assertEqual(provider, "ai_horde")
        self.assertEqual(captured["url"], "https://oai.aihorde.net/v1/chat/completions")
        self.assertEqual(captured["authorization"], "Bearer 0000000000")
        self.assertEqual(captured["timeout"], 180)
        self.assertNotIn("reasoning", captured["body"])
        self.assertEqual(captured["body"]["response_format"], {"type": "json_object"})

    def test_openrouter_uses_pinned_free_model(self):
        with patch.dict(analyze.os.environ, {"OPENROUTER_API_KEY": "test-key"}, clear=True):
            router=analyze.Router.from_env()
        self.assertEqual(router.providers[0].name, "openrouter")
        self.assertEqual(router.providers[0].model, "openrouter/free")

    def test_http_429_records_retry_after(self):
        error=urllib.error.HTTPError(
            "https://example.invalid/chat/completions",
            429,
            "Too Many Requests",
            {"Retry-After": "30"},
            None,
        )
        router=analyze.Router([analyze.Provider("openrouter","https://example.invalid","m","k")])
        with patch.object(analyze.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(RuntimeError):
                router.complete([{"role":"user","content":"test"}])
        self.assertIn("HTTP 429", router.logs[0]["error"])
        self.assertIn("retry_after=30", router.logs[0]["error"])

    def test_request_uses_json_mode_and_bounded_output(self):
        class Response:
            headers = {"Content-Type": "application/json"}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return b'{"choices":[{"message":{"content":"{\\"findings\\":[]}"}}],"usage":{"completion_tokens":4}}'

        router=analyze.Router([analyze.Provider("openrouter","https://example.invalid","m","k")])
        captured={}
        def fake_urlopen(req, timeout):
            captured["body"]=json.loads(req.data)
            captured["accept"]=req.get_header("Accept")
            return Response()
        with patch.object(analyze.urllib.request, "urlopen", side_effect=fake_urlopen):
            answer, provider, model=router.complete([{"role":"user","content":"test"}])
        self.assertEqual(json.loads(answer), {"findings":[]})
        self.assertEqual(captured["body"]["response_format"], {"type":"json_object"})
        self.assertEqual(captured["body"]["reasoning"], {"enabled": False})
        self.assertEqual(captured["body"]["max_tokens"], 1800)
        self.assertEqual(captured["accept"], "application/json")

    def test_github_token_does_not_enable_retired_provider(self):
        with patch.dict(analyze.os.environ, {"GITHUB_TOKEN": "dummy"}, clear=True):
            router=analyze.Router.from_env()
        self.assertNotIn("github-models", [p.name for p in router.providers])

    def test_empty_provider_content_falls_back_without_type_error(self):
        class Response:
            def __init__(self, body):
                self.body = body
                self.headers = {"Content-Type": "application/json"}
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, limit):
                return self.body

        empty = b'{"choices":[{"message":{"content":null}}],"usage":{"completion_tokens":1}}'
        valid = b'{"choices":[{"message":{"content":"ok"}}],"usage":{"completion_tokens":1}}'
        providers = [
            analyze.Provider("nvidia", "https://example.invalid", "m", "k"),
            analyze.Provider("gemini", "https://example.invalid", "m", "k"),
        ]
        router = analyze.Router(providers)
        with patch.object(analyze.urllib.request, "urlopen", side_effect=[Response(empty), Response(valid)]):
            answer, provider, model = router.complete([{"role": "user", "content": "test"}])
        self.assertEqual(answer, "ok")
        self.assertEqual(provider, "gemini")
        self.assertIn("no text content", router.logs[0]["error"])
        self.assertIn("message_keys=content", router.logs[0]["error"])

    def test_verifier_uses_different_provider(self):
        ps=[analyze.Provider("nvidia","https://example.invalid","m","k"),analyze.Provider("gemini","https://example.invalid","m","k")]
        router=analyze.Router(ps)
        self.assertEqual(router.ordered("reason")[0].name,"nvidia")
        self.assertEqual(router.ordered("reason",exclude={"nvidia"})[0].name,"gemini")

    def test_line_excerpt_rejects_invalid_ranges(self):
        self.assertEqual(analyze.lines_excerpt("one\ntwo",1,2),"1: one\n2: two")
        self.assertEqual(analyze.lines_excerpt("one\ntwo",0,2),"")

if __name__=="__main__":
    unittest.main()
