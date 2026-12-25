"""Matrix adapter: browser-vault one-time-code prompt (reply consumed and redacted)."""

from unittest.mock import AsyncMock

import pytest

from gateway.config import PlatformConfig
from gateway.platforms.base import SendResult
from plugins.platforms.matrix.adapter import MatrixAdapter


def _adapter() -> MatrixAdapter:
    a = MatrixAdapter(PlatformConfig(
        enabled=True, token="syt_test_token",
        extra={"homeserver": "https://matrix.example.org", "user_id": "@bot:example.org"}))
    a._is_dm_room = AsyncMock(return_value=True)
    a.redact_message = AsyncMock(return_value=True)
    a.edit_message = AsyncMock(return_value=SendResult(success=True, message_id="$edit"))
    return a


@pytest.mark.asyncio
async def test_prompt_registers_and_reply_is_consumed():
    a = _adapter()
    a.send = AsyncMock(return_value=SendResult(success=True, message_id="$card"))
    submitted = []

    result = await a.send_vault_code_prompt(
        "!room:example.org", "example.com", "code by SMS", user_id="@alice:example.org",
        submit=lambda code: submitted.append(code) or True, timeout_s=600)
    assert result.success and result.message_id == "$card"

    consumed = await a._consume_matrix_vault_code(
        "!room:example.org", "@alice:example.org", "$reply", " 123456 ", {})

    assert consumed is True
    assert submitted == ["123456"]
    a.redact_message.assert_awaited_once_with("!room:example.org", "$reply", "one-time code")
    assert await a._consume_matrix_vault_code(
        "!room:example.org", "@alice:example.org", "$other", "hello", {}) is False


@pytest.mark.asyncio
async def test_other_user_cannot_answer_the_card():
    a = _adapter()
    a.send = AsyncMock(return_value=SendResult(success=True, message_id="$card"))
    submitted = []
    await a.send_vault_code_prompt(
        "!room:example.org", "example.com", "", user_id="@alice:example.org",
        submit=lambda code: submitted.append(code) or True, timeout_s=600)

    assert await a._consume_matrix_vault_code(
        "!room:example.org", "@mallory:example.org", "$reply", "123456",
        {"m.in_reply_to": {"event_id": "$card"}}) is False
    assert submitted == []


@pytest.mark.asyncio
async def test_late_reply_to_ended_card_is_swallowed():
    a = _adapter()
    a.send = AsyncMock(return_value=SendResult(success=True, message_id="$card"))
    await a.send_vault_code_prompt(
        "!room:example.org", "example.com", "", user_id="@alice:example.org",
        submit=lambda code: True, timeout_s=600)
    await a._retire_matrix_vault_code(("!room:example.org", "$card"), "ended")
    a.redact_message.reset_mock()

    consumed = await a._consume_matrix_vault_code(
        "!room:example.org", "@alice:example.org", "$reply", "123456",
        {"m.in_reply_to": {"event_id": "$card"}})
    assert consumed is True
    a.redact_message.assert_awaited_once_with("!room:example.org", "$reply", "one-time code")


@pytest.mark.asyncio
async def test_card_gets_outcome_footer():
    a = _adapter()
    a.send = AsyncMock(return_value=SendResult(success=True, message_id="$card"))
    await a.send_vault_code_prompt(
        "!room:example.org", "example.com", "", user_id="@alice:example.org",
        submit=lambda code: True, timeout_s=600)
    a.edit_message.reset_mock()

    await a._consume_matrix_vault_code(
        "!room:example.org", "@alice:example.org", "$reply", "123456", {})
    a.edit_message.assert_awaited_once()
    args, kwargs = a.edit_message.await_args
    assert args[1] == "$card" and kwargs.get("finalize") is True
