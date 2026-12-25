"""Matrix ``delete_message`` is implemented as a redaction."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

from gateway.config import PlatformConfig
from plugins.platforms.matrix.adapter import MatrixAdapter


def _adapter_with_client() -> MatrixAdapter:
    a = MatrixAdapter(PlatformConfig(
        enabled=True, token="syt_test_token",
        extra={"homeserver": "https://matrix.example.org", "user_id": "@bot:example.org"}))
    a._client = MagicMock()
    a._client.redact = AsyncMock(return_value="$redaction")
    return a


def test_delete_message_redacts_the_event_with_a_reason():
    adapter = _adapter_with_client()
    assert asyncio.run(adapter.delete_message("!room:example.org", "$msg")) is True
    adapter._client.redact.assert_awaited_once()
    args, kwargs = adapter._client.redact.call_args
    assert args == ("!room:example.org", "$msg")
    assert kwargs == {"reason": "deleted"}


def test_delete_message_returns_false_when_disconnected():
    adapter = MatrixAdapter(PlatformConfig(
        enabled=True, token="syt_test_token",
        extra={"homeserver": "https://matrix.example.org", "user_id": "@bot:example.org"}))
    assert asyncio.run(adapter.delete_message("!room:example.org", "$msg")) is False


def test_delete_message_returns_false_on_redact_error():
    adapter = _adapter_with_client()
    adapter._client.redact = AsyncMock(side_effect=RuntimeError("M_FORBIDDEN"))
    assert asyncio.run(adapter.delete_message("!room:example.org", "$msg")) is False
