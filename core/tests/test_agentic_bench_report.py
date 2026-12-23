# SPDX-License-Identifier: Apache-2.0
"""GEO-13 : la porte « ≥ 85 % sur 2 fournisseurs » est calculée, pas déclarée ; le mode
« fournisseur réel » est joué ici contre un faux serveur compatible OpenAI en loopback."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from scripts import agentic_bench as bench


def _run(tmp_path, name, passed, total=40):
    results = [bench.TaskResult(id=f"T{i}", ok=i < passed, detail="") for i in range(total)]
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps(bench.summarize(name, "m", results)))
    return str(p)


def test_gate_is_green_only_with_two_providers_above_the_floor(tmp_path, capsys):
    a, b = _run(tmp_path, "hosted", 36), _run(tmp_path, "vllm", 35)
    assert bench.main(["report", a, b, "--floor", "0.85"]) == 0
    assert "verte" in capsys.readouterr().out
    low = _run(tmp_path, "vllm-low", 30)
    assert bench.main(["report", a, low]) == 1
    assert bench.main(["report", a]) == 1  # un seul fournisseur ne suffit pas


class _FakeOpenAI(BaseHTTPRequestHandler):
    """Appelle `whoami` au 1er tour, répond au 2e ; vérifie la clé d'API."""

    seen_auth: list[str] = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen_auth.append(self.headers.get("Authorization", ""))
        if body["messages"][-1]["role"] == "tool":
            msg = {"content": "Votre nom d'utilisateur est mockuser."}
        else:
            call = {"name": "whoami", "arguments": "{}"}
            msg = {
                "content": None,
                "tool_calls": [{"id": "c1", "type": "function", "function": call}],
            }
        out = json.dumps(
            {"choices": [{"message": msg}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}
        )
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out.encode())

    def log_message(self, *a):
        pass


@pytest.fixture
def fake_llm():
    server = HTTPServer(("127.0.0.1", 0), _FakeOpenAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
    server.shutdown()


@pytest.mark.postgis
def test_live_mode_needs_the_private_endpoint_opt_in(core_db, fake_llm, monkeypatch):
    monkeypatch.setenv("BENCH_LLM_API_URL", fake_llm)
    monkeypatch.setenv("BENCH_LLM_MODEL", "fake-model")
    monkeypatch.setenv("BENCH_LLM_API_KEY", "k-secret")
    task = [t for t in bench.load_tasks() if t["id"] == "R01"]

    def play():
        return asyncio.run(
            bench.run_bench(
                task, bench._live_factory(), database_url=core_db, extra_env=bench.live_env()
            )
        )

    monkeypatch.delenv("BENCH_LLM_ALLOW_PRIVATE", raising=False)
    refused = play()  # loopback interdit par défaut : la garde d'egress s'applique au banc
    assert not refused[0].ok and "EgressBlockedError" in refused[0].detail
    assert _FakeOpenAI.seen_auth == []

    monkeypatch.setenv("BENCH_LLM_ALLOW_PRIVATE", "1")
    (result,) = play()
    assert result.ok, result.detail
    assert result.turns == 2 and result.prompt_tokens == 14
    assert set(_FakeOpenAI.seen_auth) == {"Bearer k-secret"}


def test_live_factory_picks_the_native_client_and_its_hosted_url(monkeypatch):
    """P19 : le banc joue les clients natifs (REV-542), pas seulement le compatible OpenAI ;
    l'URL est facultative pour une API hébergée, et la garde d'egress voit la même URL."""
    from app.copilot.llm_provider import (
        AnthropicLLMProvider,
        OllamaLLMProvider,
        OpenAICompatibleLLMProvider,
    )

    monkeypatch.setenv("BENCH_LLM_MODEL", "m")
    monkeypatch.delenv("BENCH_LLM_API_URL", raising=False)
    monkeypatch.setenv("BENCH_LLM_PROVIDER", "anthropic")
    provider = bench._live_factory()({}, {})
    assert type(provider) is AnthropicLLMProvider
    assert provider._api_url == "https://api.anthropic.com/v1/messages"
    assert bench.live_env()["CORE_LLM_API_URL"] == provider._api_url

    monkeypatch.setenv("BENCH_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("BENCH_LLM_API_URL", "http://127.0.0.1:11434/api/chat")
    assert type(bench._live_factory()({}, {})) is OllamaLLMProvider

    monkeypatch.delenv("BENCH_LLM_PROVIDER")  # défaut historique : compatible OpenAI
    assert type(bench._live_factory()({}, {})) is OpenAICompatibleLLMProvider

    monkeypatch.setenv("BENCH_LLM_PROVIDER", "ollama")
    monkeypatch.delenv("BENCH_LLM_API_URL")  # pas d'URL par défaut hors API hébergée
    with pytest.raises(SystemExit, match="BENCH_LLM_API_URL"):
        bench.live_env()
    monkeypatch.setenv("BENCH_LLM_PROVIDER", "nope")
    with pytest.raises(SystemExit, match="BENCH_LLM_PROVIDER"):
        bench._live_factory()
