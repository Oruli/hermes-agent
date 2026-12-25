"""Matrix adapter: text-then-photo pairing folds a pending text batch into the media turn."""

import asyncio

import pytest

from gateway.config import Platform, PlatformConfig
from gateway.platforms.event import MessageEvent, MessageType
from gateway.session import SessionSource
from plugins.platforms.matrix.adapter import MatrixAdapter


def _adapter() -> MatrixAdapter:
    a = MatrixAdapter(PlatformConfig(
        enabled=True, token="syt_test_token",
        extra={"homeserver": "https://matrix.example.org", "user_id": "@bot:example.org"}))
    a._text_batch_delay_seconds = 30.0
    a._text_batch_split_delay_seconds = 60.0
    return a


def _source(user: str = "@alice:example.org") -> SessionSource:
    return SessionSource(platform=Platform.MATRIX, chat_id="!r:example.org", chat_type="dm",
                         user_id=user, user_name="Alice")


@pytest.mark.asyncio
async def test_pending_text_is_absorbed_into_media_event():
    a = _adapter()
    text = MessageEvent(text="what is this?", message_type=MessageType.TEXT, source=_source(),
                        message_id="$t1")
    media = MessageEvent(text="", message_type=MessageType.PHOTO, source=_source(),
                         message_id="$m1", media_urls=["/tmp/x.png"], media_types=["image/png"])

    a._enqueue_text_event(text)
    await asyncio.sleep(0)
    assert a._pending_text_batches

    assert a._pair_with_pending_text(media) is True
    assert media.text == "what is this?"
    assert media.message_id == "$m1"
    assert not a._pending_text_batches
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_other_senders_text_is_not_absorbed():
    a = _adapter()
    text = MessageEvent(text="mine", message_type=MessageType.TEXT, source=_source(),
                        message_id="$t1")
    media = MessageEvent(text="", message_type=MessageType.PHOTO,
                         source=_source("@bob:example.org"), message_id="$m1")

    a._enqueue_text_event(text)
    await asyncio.sleep(0)
    assert a._pair_with_pending_text(media) is False
    assert media.text == ""
    assert a._pending_text_batches
