"""``nustd.llm``: the presets' config, and one chat call against a mocked endpoint.

No model runs: the endpoint is an ``httpx.MockTransport`` that records the
request body and answers like a chat/completions server.
"""

from __future__ import annotations

import json

import httpx
import pytest
from _support.brackets import config

import nu
import nustd.llm
from nustd.llm import LLMFabric, LLMRef


class Conf(nu.Shape):
    """Config a test reads from mem, to show preset arguments may be terms."""

    host = nu.StrRef.slot()
    port = nu.IntRef.slot()
    model = nu.StrRef.slot()
    temperature = nu.FloatRef.slot()


CONF = {"host": "red", "port": 8080, "model": "qwen3", "temperature": 0.2}


def test_ollama_builds_its_url_when_it_opens():
    spec = nustd.llm.ollama(host=Conf.host, port=Conf.port, model=Conf.model)
    ctx = nu.Context().bind(dict, dict(CONF), Conf)
    cls, _, kwargs, _, _, _ = spec._config_values(ctx)
    assert cls is LLMFabric
    assert kwargs["base_url"] == "http://red:8080"
    assert kwargs["model"] == "qwen3"


def test_a_literal_preset_is_the_same_config():
    kwargs = config(nustd.llm.ollama(host="red", port=8080, model="qwen3"))["kwargs"]
    assert kwargs["base_url"] == "http://red:8080"
    assert kwargs["defaults"] == {}
    assert "headers" not in kwargs


def test_defaults_and_headers_may_be_terms():
    spec = nustd.llm.endpoint(
        "http://x", headers={"X-A": "1"}, temperature=Conf.temperature, max_tokens=5
    )
    ctx = nu.Context().bind(dict, dict(CONF), Conf)
    kwargs = spec._config_values(ctx)[2]
    assert kwargs["defaults"] == {"temperature": 0.2, "max_tokens": 5}
    assert kwargs["headers"] == {"X-A": "1"}


@pytest.fixture
def sent(monkeypatch):
    """Every request body the mocked endpoint got."""
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        reply = {"role": "assistant", "content": f"to {body['model']}"}
        return httpx.Response(200, json={"model": body["model"], "choices": [{"message": reply}]})

    real = httpx.Client

    def client(**kwargs: object) -> httpx.Client:
        return real(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr("nustd.llm.fabric.httpx.Client", client)
    return bodies


def test_a_computed_preset_reaches_the_request(sent):
    llm = LLMRef()
    app = nustd.llm.ollama(
        host=Conf.host,
        port=Conf.port,
        model=Conf.model,
        temperature=Conf.temperature,
        body=nu.Dict(llm.chat(prompt="hi"))["text"],
    )
    text, _ = nu.run(app, nu.Context().bind(dict, dict(CONF), Conf))
    assert text == "to qwen3"
    assert sent == [
        {"model": "qwen3", "messages": [{"role": "user", "content": "hi"}], "temperature": 0.2}
    ]


def test_a_preset_without_a_body_goes_in_a_with(sent):
    app = nu.With(
        nustd.llm.endpoint("http://x", model="m"),
        body=nu.Dict(LLMRef().chat(prompt="yo", model="n"))["text"],
    )
    text, _ = nu.run(app)
    assert text == "to n"
