"""Exercise persistent Telegram file reuse with a temporary database."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from pyrogram.enums import MessageMediaType
from pyrogram.errors import FileReferenceExpired

from test_social_downloader import ROOT, load_module
from test_sqlite_database import store


class SocialCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_replay_after_restart_and_expiry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.db"
            db = store.Database(path)
            module = SimpleNamespace(database=lambda: db)
            with patch.dict(sys.modules, {"userbot.database": module}):
                cache = load_module("test_cache", ROOT / "userbot/helpers/social_cache.py")
            cache.remember("url", SimpleNamespace(
                media=MessageMediaType.VIDEO, media_group_id=None, caption="title",
                video=SimpleNamespace(file_id="telegram-id", file_size=100),
            ))
            db.close()
            db = store.Database(path)
            try:
                bot = SimpleNamespace(send_cached_media=AsyncMock())
                self.assertFalse(await cache.replay("url", bot, 123, 45, max_size=50))
                self.assertTrue(await cache.replay("url", bot, 123, 45))
                call = bot.send_cached_media.await_args
                self.assertEqual(call.args, (123, "telegram-id"))
                self.assertEqual(call.kwargs["reply_parameters"].message_id, 45)
                bot.send_cached_media.side_effect = FileReferenceExpired()
                self.assertFalse(await cache.replay("url", bot, 123, 45))
                self.assertIsNone(db["social_media"].find_one({"url": "url"}))
            finally:
                db.close()
