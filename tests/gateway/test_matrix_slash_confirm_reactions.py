"""Matrix reaction-based slash-command confirmations (once / always / cancel)."""

import asyncio
import time
from unittest.mock import AsyncMock

import pytest

from gateway.config import PlatformConfig
from gateway.platforms.base import SendResult
from plugins.platforms.matrix.adapter import MatrixAdapter, _MatrixSlashConfirmPrompt


def _make_adapter() -> MatrixAdapter:
    a = MatrixAdapter(PlatformConfig(
        enabled=True, token="syt_test_token",
        extra={"homeserver": "https://matrix.example.org", "user_id": "@bot:example.org"}))
    a._allowed_user_ids = {"@alice:example.org", "@bob:example.org"}
    a._authorization_check = None
    a._client = object()
    a.send = AsyncMock(return_value=SendResult(success=True))
    return a


@pytest.fixture(autouse=True)
def _clean_slash_confirms():
    from approval import slash_confirm

    with slash_confirm._lock:
        slash_confirm._pending.clear()
    yield
    with slash_confirm._lock:
        slash_confirm._pending.clear()


def test_slash_confirm_maps_each_reaction_to_a_choice():
    assert MatrixAdapter._SLASH_CONFIRM_REACTIONS == {
        "✅": "once", "♾️": "always", "❎": "cancel"}
    assert MatrixAdapter._SLASH_CONFIRM_EMOJI == ("✅", "♾️", "❎")


def test_send_slash_confirm_registers_prompt_and_seeds_reactions():
    adapter = _make_adapter()
    adapter._send_reaction = AsyncMock(side_effect=lambda room, event, emoji: f"$r:{emoji}")
    adapter.send = AsyncMock(return_value=SendResult(success=True, message_id="$card"))

    result = asyncio.run(adapter.send_slash_confirm(
        "!room:example.org", "Confirm reload", "Reloading MCP invalidates the cache.",
        "sess-1", "cid-1", metadata={"requester_user_id": "@alice:example.org"}))

    assert result.success
    prompt = adapter._slash_confirm_prompts_by_event["$card"]
    assert isinstance(prompt, _MatrixSlashConfirmPrompt)
    assert (prompt.session_key, prompt.confirm_id) == ("sess-1", "cid-1")
    assert prompt.requester_user_id == "@alice:example.org"
    assert sorted(prompt.bot_reaction_events) == sorted(MatrixAdapter._SLASH_CONFIRM_EMOJI)
    sent_text = adapter.send.await_args.args[1]
    assert "Confirm reload" in sent_text and "Reloading MCP invalidates the cache." in sent_text
    for emoji in MatrixAdapter._SLASH_CONFIRM_EMOJI:
        assert emoji in sent_text


@pytest.mark.parametrize(("emoji", "expected_choice"), [
    ("✅", "once"), ("♾️", "always"), ("❎", "cancel")])
def test_confirm_reaction_resolves_pending_slash_confirm(emoji, expected_choice):
    from approval import slash_confirm

    recorded = []

    async def _handler(choice):
        recorded.append(choice)
        return "confirm-result-text"

    slash_confirm.register(
        "sess-1", "cid-1", "/reload mcp", _handler,
        authority={"requester_id": "@alice:example.org", "requester_name": "Alice",
                   "chat_type": "dm", "approvers": ["*"]})
    adapter = _make_adapter()
    prompt = _MatrixSlashConfirmPrompt(
        chat_id="!room:example.org", message_id="$p", session_key="sess-1", confirm_id="cid-1",
        requester_user_id="@alice:example.org", expires_at=time.monotonic() + 60)
    adapter._slash_confirm_prompts_by_event["$p"] = prompt

    handled = asyncio.run(adapter._handle_slash_confirm_reaction(
        "!room:example.org", "$p", emoji, "@alice:example.org"))

    assert handled is True
    assert recorded == [expected_choice]
    assert prompt.resolved
    assert "$p" not in adapter._slash_confirm_prompts_by_event
    assert slash_confirm.get_pending("sess-1") is None
    adapter.send.assert_awaited()
    assert adapter.send.await_args.args[1] == "confirm-result-text"


def test_non_requester_is_refused_when_approvers_are_narrowed():
    from approval import slash_confirm

    called = []

    async def _handler(choice):
        called.append(choice)
        return "should not run"

    slash_confirm.register(
        "sess-1", "cid-1", "/reload mcp", _handler,
        authority={"requester_id": "@alice:example.org", "requester_name": "Alice",
                   "chat_type": "group", "approvers": []})
    adapter = _make_adapter()
    prompt = _MatrixSlashConfirmPrompt(
        chat_id="!room:example.org", message_id="$p", session_key="sess-1", confirm_id="cid-1",
        requester_user_id="@alice:example.org", expires_at=time.monotonic() + 60)
    adapter._slash_confirm_prompts_by_event["$p"] = prompt

    handled = asyncio.run(adapter._handle_slash_confirm_reaction(
        "!room:example.org", "$p", "✅", "@bob:example.org"))

    assert handled is True
    assert called == []
    assert not prompt.resolved
    assert adapter._slash_confirm_prompts_by_event["$p"] is prompt
    assert slash_confirm.get_pending("sess-1") is not None
    adapter.send.assert_awaited()


def test_unknown_reaction_key_leaves_prompt_live():
    from approval import slash_confirm

    called = []

    async def _handler(choice):
        called.append(choice)
        return "nope"

    slash_confirm.register(
        "sess-1", "cid-1", "/reload mcp", _handler,
        authority={"requester_id": "@alice:example.org", "requester_name": "Alice",
                   "chat_type": "dm", "approvers": ["*"]})
    adapter = _make_adapter()
    prompt = _MatrixSlashConfirmPrompt(
        chat_id="!room:example.org", message_id="$p", session_key="sess-1", confirm_id="cid-1",
        requester_user_id="@alice:example.org", expires_at=time.monotonic() + 60)
    adapter._slash_confirm_prompts_by_event["$p"] = prompt

    handled = asyncio.run(adapter._handle_slash_confirm_reaction(
        "!room:example.org", "$p", "👍", "@alice:example.org"))

    assert handled is True
    assert called == []
    assert adapter._slash_confirm_prompts_by_event["$p"] is prompt
    assert not prompt.resolved
