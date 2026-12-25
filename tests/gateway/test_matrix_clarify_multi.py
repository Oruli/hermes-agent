"""Matrix adapter: multi-select clarify — toggle numbers, ✅ submits the checked labels."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from gateway.config import PlatformConfig
from gateway.platforms.base import SendResult
from plugins.platforms.matrix.adapter import MatrixAdapter


def _adapter() -> MatrixAdapter:
    a = MatrixAdapter(PlatformConfig(
        enabled=True, token="syt_test_token",
        extra={"homeserver": "https://matrix.example.org", "user_id": "@bot:example.org"}))
    a._client = MagicMock()
    a.send = AsyncMock(return_value=SendResult(success=True, message_id="$c1"))
    a.edit_message = AsyncMock(return_value=SendResult(success=True, message_id="$e"))
    a._send_reaction = AsyncMock(return_value="$react")
    return a


@pytest.mark.asyncio
async def test_multi_select_prompt_has_send_control_and_toggles():
    a = _adapter()
    entry = SimpleNamespace(multi_select=True, choices=["A", "B", "C"])
    with patch("approval.clarify_gateway.get_pending", return_value=entry), \
         patch("approval.clarify_gateway.get_clarify_timeout", return_value=600):
        result = await a.send_clarify("!r:example.org", "Which?", ["A", "B", "C"], "cid1", "sess")

    assert result.success
    sent_text = a.send.await_args[0][1]
    assert "☐ A" in sent_text and "✅" in sent_text

    prompt = a._clarify_prompts_by_event["$c1"]
    assert prompt.multi is True
    assert "✅" in prompt.bot_reaction_events

    await a._resolve_matrix_clarify_reaction("!r:example.org", "$c1", "@alice:example.org", "1️⃣", prompt)
    assert prompt.selected == {0}
    assert "☑ A" in a.edit_message.await_args[0][2]

    await a._resolve_matrix_clarify_reaction("!r:example.org", "$c1", "@alice:example.org", "3️⃣", prompt)
    assert prompt.selected == {0, 2}

    with patch("approval.clarify_gateway.resolve_gateway_clarify", return_value=True) as resolve:
        await a._resolve_matrix_clarify_reaction("!r:example.org", "$c1", "@alice:example.org", "✅", prompt)

    payload = resolve.call_args[0][1]
    assert json.loads(payload) == ["A", "C"]
    assert prompt.resolved is True
    assert "$c1" not in a._clarify_prompts_by_event


@pytest.mark.asyncio
async def test_multi_select_needs_a_tick_before_send():
    a = _adapter()
    entry = SimpleNamespace(multi_select=True, choices=["A", "B"])
    with patch("approval.clarify_gateway.get_pending", return_value=entry), \
         patch("approval.clarify_gateway.get_clarify_timeout", return_value=600):
        await a.send_clarify("!r:example.org", "Which?", ["A", "B"], "cid2", "sess")
    prompt = a._clarify_prompts_by_event["$c1"]

    with patch("approval.clarify_gateway.resolve_gateway_clarify") as resolve:
        await a._resolve_matrix_clarify_reaction("!r:example.org", "$c1", "@alice:example.org", "✅", prompt)

    resolve.assert_not_called()
    assert prompt.resolved is False
