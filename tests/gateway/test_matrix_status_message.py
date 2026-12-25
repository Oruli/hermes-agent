"""Matrix adapter: send_or_update_status keeps one edited bubble per (chat, key)."""

from unittest.mock import AsyncMock

import pytest

from gateway.config import PlatformConfig
from gateway.platforms.base import SendResult
from plugins.platforms.matrix.adapter import MatrixAdapter


def _adapter() -> MatrixAdapter:
    return MatrixAdapter(PlatformConfig(
        enabled=True, token="syt_test_token",
        extra={"homeserver": "https://matrix.example.org", "user_id": "@bot:example.org"}))


@pytest.mark.asyncio
async def test_repeated_status_edits_same_message():
    a = _adapter()
    a.send = AsyncMock(return_value=SendResult(success=True, message_id="$s1"))
    a.edit_message = AsyncMock(return_value=SendResult(success=True, message_id="$edit"))

    first = await a.send_or_update_status("!r:example.org", "turn-status", "working")
    second = await a.send_or_update_status("!r:example.org", "turn-status", "done")

    assert first.success and second.success
    a.send.assert_awaited_once_with("!r:example.org", "working", metadata=None)
    a.edit_message.assert_awaited_once_with("!r:example.org", "$s1", "done", finalize=True)
    # The cached id stays the original event, never the m.replace event id.
    assert a._status_message_ids[("!r:example.org", "turn-status")] == "$s1"


@pytest.mark.asyncio
async def test_different_keys_get_their_own_message():
    a = _adapter()
    a.send = AsyncMock(side_effect=[
        SendResult(success=True, message_id="$s1"),
        SendResult(success=True, message_id="$s2"),
    ])
    a.edit_message = AsyncMock()

    await a.send_or_update_status("!r:example.org", "k1", "one")
    await a.send_or_update_status("!r:example.org", "k2", "two")
    await a.send_or_update_status("!r:example.org", "k1", "one again")

    assert a.send.await_count == 2
    a.edit_message.assert_awaited_once_with("!r:example.org", "$s1", "one again", finalize=True)


@pytest.mark.asyncio
async def test_failed_edit_falls_back_to_new_message():
    a = _adapter()
    a.send = AsyncMock(side_effect=[
        SendResult(success=True, message_id="$s1"),
        SendResult(success=True, message_id="$s2"),
    ])
    a.edit_message = AsyncMock(return_value=SendResult(success=False, error="nope"))

    await a.send_or_update_status("!r:example.org", "k", "one")
    await a.send_or_update_status("!r:example.org", "k", "two")

    assert a.send.await_count == 2
    assert a._status_message_ids[("!r:example.org", "k")] == "$s2"
