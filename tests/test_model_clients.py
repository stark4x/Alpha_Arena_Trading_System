# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Exercise the actual SDK serializers and decoders without a network or credentials."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from src.catalog import DEEPSEEK, FABLE, GEMINI, MODELS, OPENAI, OPUS, configured_model
from src.main import load_config, setup_model_manager
from src.model_manager import (
    AnthropicClient,
    DeepSeekClient,
    GeminiClient,
    ModelManager,
    OpenAIClient,
)
from src.model_manager.base import InvalidReply
from src.models import AgentConfig


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    for provider in ("OPENAI", "DEEPSEEK", "GOOGLE", "ANTHROPIC"):
        for suffix in ("MODEL", "BASE_URL", "API_KEY"):
            monkeypatch.delenv(f"{provider}_{suffix}", raising=False)
    monkeypatch.delenv("ANTHROPIC_FALLBACK", raising=False)
    monkeypatch.delenv("GOOGLE_GENAI_USE_VERTEXAI", raising=False)


@pytest.fixture
def wire(monkeypatch):
    requests, replies = [], []

    async def send(client, request, *args, **kwargs):
        requests.append((request.url.path, json.loads(request.content)))
        status, body = replies.pop(0)
        return httpx.Response(status, request=request, json=body)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    return requests, replies


def message(model, reason="end_turn"):
    return 200, {
        "type": "message",
        "id": "msg_test",
        "role": "assistant",
        "model": model,
        "stop_reason": reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 2, "output_tokens": 2},
        "content": [
            {"type": "thinking", "thinking": "internal", "signature": "dummy"},
            {"type": "text", "text": "HOLD"},
        ],
    }


def error(status, kind, description):
    return status, {"type": "error", "error": {"type": kind, "message": description}}


def test_all_profiles_use_same_models_and_respect_enabled(monkeypatch):
    for profile in ("default", "testnet", "monk_crypto", "monk_crypto_mainnet", "monk_equities"):
        cfg = load_config(Path("config") / f"{profile}.yaml")
        assert {a["name"]: a["model"] for a in cfg["agents"]} == MODELS
        for a in cfg["agents"]:
            monkeypatch.setenv(a["api_key_env"], "dummy")
        clients = setup_model_manager([AgentConfig(**a) for a in cfg["agents"]]).clients
        assert set(clients) == {a["name"] for a in cfg["agents"] if a["enabled"]}
        assert all(client.model_name == MODELS[name] for name, client in clients.items())


async def test_claude_profile_uses_only_testnet_and_supports_opus(wire, monkeypatch):
    path = Path("config/claude_testnet.yaml")
    cfg = load_config(path)
    assert cfg["mode"] == "testnet"
    for key in ("exchange_url", "rpc_url", "wss_url"):
        assert "api.hyperliquid-testnet.xyz/" in cfg["hl"][key]
    (agent,) = [AgentConfig(**a) for a in cfg["agents"]]
    assert agent.name == "claude" and agent.model == FABLE
    assert agent.wallet_env == "HL_WALLET_ANTHROPIC_TESTNET"
    assert agent.account_address_env == "HL_ADDR_ANTHROPIC_TESTNET"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    manager = setup_model_manager([agent])
    requests, replies = wire
    replies.extend([error(404, "not_found_error", f"model: {FABLE}"), message(OPUS)])
    assert await manager.query("claude", "test") == "HOLD"
    assert [d["model"] for _, d in requests] == [FABLE, OPUS]
    monkeypatch.setenv("ANTHROPIC_MODEL", OPUS)
    assert load_config(path)["agents"][0]["model"] == OPUS


def test_local_override_respects_provider(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", OPUS)
    assert configured_model(FABLE, "ANTHROPIC_API_KEY") == OPUS
    monkeypatch.setenv("ANTHROPIC_MODEL", "")
    assert configured_model(FABLE, "ANTHROPIC_API_KEY") == FABLE
    monkeypatch.setenv("ANTHROPIC_MODEL", OPENAI)
    with pytest.raises(ValueError):
        configured_model(FABLE, "ANTHROPIC_API_KEY")
    with pytest.raises(ValueError):
        configured_model(FABLE, "GOOGLE_API_KEY")


async def test_openai_responses(wire):
    requests, replies = wire
    replies.append(
        (
            200,
            {
                "object": "response",
                "id": "resp_test",
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "id": "out_test",
                        "role": "assistant",
                        "status": "completed",
                        "content": [{"type": "output_text", "text": "HOLD", "annotations": []}],
                    }
                ],
            },
        )
    )
    assert await OpenAIClient("dummy").query("snapshot") == "HOLD"
    path, body = requests[0]
    assert path.endswith("/responses")
    assert body["model"] == OPENAI and body["input"] == "snapshot"
    assert body["store"] is False and body["reasoning"]["effort"] == "low"
    assert "temperature" not in body and "max_tokens" not in body


async def test_deepseek_final_output_only(wire):
    requests, replies = wire
    replies.append(
        (
            200,
            {
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "reasoning_content": "hidden",
                            "content": "HOLD",
                        },
                    }
                ]
            },
        )
    )
    assert await DeepSeekClient("dummy").query("test") == "HOLD"
    path, body = requests[0]
    assert path.endswith("/chat/completions") and body["model"] == DEEPSEEK
    assert body["reasoning_effort"] == "low"


async def test_gemini_async(wire):
    requests, replies = wire
    replies.append(
        (
            200,
            {
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "index": 0,
                        "content": {
                            "role": "model",
                            "parts": [{"thought": True, "text": "hidden"}, {"text": "HOLD"}],
                        },
                    }
                ]
            },
        )
    )
    assert await GeminiClient("dummy").query("test") == "HOLD"
    path, body = requests[0]
    assert path.endswith(f"/models/{GEMINI}:generateContent")
    thinking = body["generationConfig"]["thinkingConfig"]
    assert thinking.get("thinking_level", thinking.get("thinkingLevel")) == "LOW"
    assert body["generationConfig"]["maxOutputTokens"] == 32768


@pytest.mark.parametrize(
    "status,kind,detail",
    [
        (403, "permission_error", "No access to this model"),
        (404, "not_found_error", f"model: {FABLE}"),
        (529, "overloaded_error", "Overloaded"),
        (503, "api_error", "Service temporarily unavailable"),
    ],
)
async def test_fable_then_opus_then_recover(wire, status, kind, detail):
    requests, replies = wire
    replies.extend([error(status, kind, detail), message(OPUS), message(FABLE)])
    client = AnthropicClient("dummy")
    assert await client.query("test") == "HOLD"
    assert client.last_model == OPUS and client.model_name == FABLE
    assert await client.query("another") == "HOLD"
    assert client.last_model == FABLE
    assert [d["model"] for _, d in requests] == [FABLE, OPUS, FABLE]
    assert all(
        "temperature" not in d and d["output_config"]["effort"] == "low" for _, d in requests
    )


@pytest.mark.parametrize(
    "reply",
    [
        error(401, "authentication_error", "Invalid credentials"),
        error(400, "invalid_request_error", "Invalid parameter"),
        error(403, "permission_error", "Insufficient credit for model"),
        error(404, "not_found_error", "Invalid endpoint"),
        error(429, "rate_limit_error", "Rate limited"),
        message(FABLE, "refusal"),
        message(FABLE, "max_tokens"),
    ],
)
async def test_no_fallback_or_retry_for_ineligible_reply(wire, reply):
    requests, replies = wire
    replies.append(reply)
    manager = ModelManager()
    manager.register_client("claude", AnthropicClient("dummy"))
    assert await manager.query("claude", "test") is None
    assert len(requests) == 1 and requests[0][1]["model"] == FABLE


@pytest.mark.parametrize("primary", [FABLE, OPUS])
async def test_disable_or_pin_fallback(wire, monkeypatch, primary):
    if primary == FABLE:
        monkeypatch.setenv("ANTHROPIC_FALLBACK", "off")
    requests, replies = wire
    replies.append(error(403, "permission_error", "No access to this model"))
    manager = ModelManager()
    manager.register_client("claude", AnthropicClient("dummy", primary))
    assert await manager.query("claude", "test") is None
    assert [payload["model"] for _, payload in requests] == [primary]


async def test_failure_after_fallback_ends_the_tick(wire):
    requests, replies = wire
    replies.extend(
        [
            error(529, "overloaded_error", "Overloaded"),
            error(503, "api_error", "Service unavailable"),
        ]
    )
    manager = ModelManager()
    client = AnthropicClient("dummy")
    manager.register_client("claude", client)
    assert await manager.query("claude", "snapshot") is None
    assert client.last_model is None
    assert [payload["model"] for _, payload in requests] == [FABLE, OPUS]


@pytest.mark.parametrize(
    "client,body",
    [
        (OpenAIClient, {"status": "incomplete", "output": []}),
        (
            DeepSeekClient,
            {"choices": [{"finish_reason": "length", "message": {"content": "partial"}}]},
        ),
        (GeminiClient, {"candidates": [{"finishReason": "MAX_TOKENS"}]}),
    ],
)
async def test_truncated_output_is_rejected(wire, client, body):
    wire[1].append((200, body))
    with pytest.raises(InvalidReply):
        await client("dummy").query("test")


async def test_timeout_is_bounded(monkeypatch):
    async def slow(*args, **kwargs):
        await asyncio.sleep(10)

    client = AnthropicClient("dummy")
    monkeypatch.setattr(client, "_message", slow)
    with pytest.raises(TimeoutError):
        await client.query("test", timeout=0.01)
