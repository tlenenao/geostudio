# SPDX-License-Identifier: Apache-2.0
import socket
import threading
import unittest
import urllib.error
from unittest import mock

from gsllm.client import ProviderError, chat
from gsllm.manifest import Model, Provider
from gsllm.protocols import ADAPTERS
from tests.fake_provider import FakeProvider, Response

MODEL = Model("acme/small", "acme-small", 32000, 4096, True, {"rpd": 100}, "published")


def provider(base_url):
    return Provider("acme", True, "openai-chat", base_url, "ACME_API_KEY", (), "may_train", 0, 0.1, (MODEL,))


OK = {"choices": [{"message": {"content": "hello"}}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}


class ClientTests(unittest.TestCase):
    def run_chat(self, *responses, env=None, **kw):
        fake = FakeProvider(list(responses))
        self.addCleanup(fake.close)
        env = {"ACME_API_KEY": "sk-secret-123"} if env is None else env
        return fake, lambda: chat(provider(fake.base_url), MODEL, env, [{"role": "user", "content": "hi"}], max_tokens=50, **kw)

    def kind_of(self, *responses, **kw):
        _, call = self.run_chat(*responses, **kw)
        with self.assertRaises(ProviderError) as e:
            call()
        return e.exception

    def test_success_returns_text_usage_and_sends_bearer(self):
        fake, call = self.run_chat(Response(200, OK, {"x-ratelimit-remaining-requests": "41", "x-ratelimit-reset-requests": "30"}))
        c = call()
        self.assertEqual((c.text, c.usage), ("hello", {"input": 7, "output": 3}))
        self.assertEqual(fake.requests[0].headers["Authorization"], "Bearer sk-secret-123")
        self.assertNotIn("urllib", fake.requests[0].headers["User-Agent"])  # refused by Groq's front (403/1010)
        self.assertEqual(fake.requests[0].path, "/chat/completions")
        self.assertEqual(c.quota["rpd"]["remaining"], 41)

    def test_429_carries_retry_after(self):
        e = self.kind_of(Response(429, {"error": "slow"}, {"retry-after": "12"}))
        self.assertEqual((e.kind, e.retry_after), ("rate_limit", 12.0))

    def test_retry_after_http_date_is_parsed_or_ignored_never_crashes(self):
        e = self.kind_of(Response(429, {}, {"Retry-After": "Wed, 21 Oct 2099 07:28:00 GMT"}))
        self.assertEqual(e.kind, "rate_limit")
        self.assertGreater(e.retry_after, 0)
        for bad in ("soon", "nan", "inf", "-5", ""):
            e = self.kind_of(Response(429, {}, {"Retry-After": bad}))
            self.assertEqual(e.kind, "rate_limit", bad)
            self.assertIn(e.retry_after, (None, 0.0), bad)

    def test_oversized_body_is_a_clean_bad_response(self):
        big = {"choices": [{"message": {"content": "x" * 500}}]}
        with mock.patch("gsllm.client.MAX_RESPONSE_BYTES", 200):
            e = self.kind_of(Response(200, big))
            self.assertEqual(e.kind, "bad_response")
            self.assertIn("too large", str(e))
            self.assertEqual(self.kind_of(Response(500, "y" * 5000)).kind, "server")  # error body read bounded too

    def test_404_is_gone_so_the_router_can_drop_the_model(self):
        self.assertEqual(self.kind_of(Response(404, {"error": "model not found"})).kind, "gone")

    def test_401_and_402_are_auth_never_retried_on_a_paid_path(self):
        for status in (401, 402, 403):
            self.assertEqual(self.kind_of(Response(status, {"error": "no"})).kind, "auth")

    def test_5xx_is_server(self):
        self.assertEqual(self.kind_of(Response(503, {"error": "down"})).kind, "server")

    def test_malformed_body_is_bad_response(self):
        self.assertEqual(self.kind_of(Response(200, {"unexpected": True})).kind, "bad_response")

    def test_non_dict_or_garbage_payloads_are_bad_response(self):
        for body in ([], None, "just text", b"\xff\xfe not json", 42, {"choices": "x"}, {"choices": [None]},
                     {"choices": [{"message": []}]}, {"choices": [{"message": {"content": "ok"}}], "usage": []},
                     {"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": "many"}}):
            self.assertEqual(self.kind_of(Response(200, body)).kind, "bad_response", repr(body))

    def test_error_body_not_utf8_or_not_json_is_still_a_clean_error(self):
        for body in (b"\xff\xfe\x00 boom", "<html>502</html>"):
            e = self.kind_of(Response(502, body))
            self.assertEqual(e.kind, "server")

    def test_error_message_never_contains_the_key(self):
        e = self.kind_of(Response(500, {"error": "bad key sk-secret-123 rejected"}))
        self.assertNotIn("sk-secret-123", str(e))

    def test_key_never_leaks_through_a_transport_error(self):
        _, call = self.run_chat(Response(200, OK))
        boom = urllib.error.URLError("refused for Bearer sk-secret-123")
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=boom):
            with self.assertRaises(ProviderError) as e:
                call()
        self.assertEqual(e.exception.kind, "server")
        self.assertNotIn("sk-secret-123", str(e.exception))

    def test_missing_key_fails_before_any_request(self):
        fake, call = self.run_chat(Response(200, OK), env={})
        with self.assertRaises(ProviderError) as e:
            call()
        self.assertEqual((e.exception.kind, len(fake.requests)), ("auth", 0))

    def test_reasoning_only_content_is_not_returned_as_text(self):
        body = {"choices": [{"message": {"content": None, "reasoning": "thinking..."}}], "usage": {}}
        self.assertEqual(self.kind_of(Response(200, body)).kind, "bad_response")

    def test_content_as_list_of_parts_is_joined(self):
        parts = [{"type": "text", "text": "hel"}, {"type": "text", "text": "lo"}, {"type": "image", "url": "x"}]
        _, call = self.run_chat(Response(200, {"choices": [{"message": {"content": parts}}]}))
        self.assertEqual(call().text, "hello")

    def test_bad_quota_headers_are_ignored_not_raised(self):
        h = {"x-ratelimit-remaining-requests": "lots", "x-ratelimit-remaining-tokens": "nan",
             "x-ratelimit-reset-tokens": "1m30s"}
        _, call = self.run_chat(Response(200, OK, h))
        self.assertEqual(call().quota, {})

    def test_unparseable_reset_defaults_but_keeps_remaining(self):
        h = {"x-ratelimit-remaining-requests": "5", "x-ratelimit-reset-requests": "6m0s"}
        _, call = self.run_chat(Response(200, OK, h))
        self.assertEqual(call().quota["rpd"], {"remaining": 5, "reset_in": 60.0})

    def test_slow_server_is_timeout(self):
        e = self.kind_of(Response(200, OK, delay=1.0), timeout=0.2)
        self.assertEqual(e.kind, "timeout")

    def test_urlerror_wrapping_a_timeout_is_timeout(self):
        _, call = self.run_chat(Response(200, OK))
        boom = urllib.error.URLError(socket.timeout("timed out"))
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=boom):
            with self.assertRaises(ProviderError) as e:
                call()
        self.assertEqual(e.exception.kind, "timeout")

    def test_redirect_is_not_followed_so_the_key_never_reaches_another_host(self):
        other = FakeProvider([Response(200, OK)])
        self.addCleanup(other.close)
        e = self.kind_of(Response(302, {}, {"Location": other.base_url + "/chat/completions"}))
        self.assertEqual(e.kind, "server")
        self.assertEqual(other.requests, [])

    def test_unknown_adapter_registry_has_openai_chat_only(self):
        self.assertEqual(set(ADAPTERS), {"openai-chat"})

    def test_json_mode_only_when_model_supports_it(self):
        _, body = ADAPTERS["openai-chat"].build(MODEL, [], 99999, True)
        self.assertEqual((body["max_tokens"], body["response_format"]), (4096, {"type": "json_object"}))
        no_json = Model("a/b", "b", 1000, 100, False, {}, "published")
        self.assertNotIn("response_format", ADAPTERS["openai-chat"].build(no_json, [], 10, True)[1])


class FakeProviderHygiene(unittest.TestCase):
    def test_close_stops_the_thread(self):
        before = threading.active_count()
        fake = FakeProvider([])
        fake.close()
        self.assertEqual(threading.active_count(), before)


if __name__ == "__main__":
    unittest.main()
