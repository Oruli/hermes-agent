"""Matrix adapter: send_animation sends GIFs via send_image (m.image)."""

from unittest.mock import AsyncMock

import pytest

from gateway.config import PlatformConfig
from gateway.platforms.base import SendResult
from plugins.platforms.matrix.adapter import MatrixAdapter


@pytest.mark.asyncio
async def test_send_animation_delegates_to_send_image():
    a = MatrixAdapter(PlatformConfig(
        enabled=True, token="syt_test_token",
        extra={"homeserver": "https://matrix.example.org", "user_id": "@bot:example.org"}))
    a.send_image = AsyncMock(return_value=SendResult(success=True))
    result = await a.send_animation("!r:example.org", "https://e.org/a.gif",
                                    caption="cap", reply_to="$m")

    assert result.success
    a.send_image.assert_awaited_once_with(
        "!r:example.org", "https://e.org/a.gif", caption="cap", reply_to="$m", metadata=None)
