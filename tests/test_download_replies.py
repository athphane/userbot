"""Exercise reply routing through the outgoing download handler and fallbacks."""

import logging
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

from pyrogram.errors import BadRequest
from test_social_downloader import ROOT, load_module


class DownloadReplyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        package = types.ModuleType("userbot")
        package.LOGS = logging.getLogger(__name__)
        package.SOCKS5_PROXY = None
        package.UserBot = types.SimpleNamespace(on_message=lambda *a, **k: lambda f: f)
        instagram = types.ModuleType("userbot.helpers.instagram")
        instagram.run_process = AsyncMock(return_value=(1, b"", b"ERROR: unavailable"))
        instagram.download_instagram_photo = AsyncMock()
        downloader = types.ModuleType("userbot.helpers.social_downloader")
        downloader.AUTO_VIDEO_LIMIT = 50 * 1024**2
        downloader.prepare_telegram_video = AsyncMock()
        downloader.download_output_args = lambda directory: ["-o", f"{directory}/media.%(autonumber)05d.%(ext)s", "--print", "after_move:%(title)j"]
        downloader.download_title = lambda stdout: "Title"
        downloader.media_caption = lambda title, url: f"{title}\n{url}"
        help_module = types.ModuleType("userbot.plugins.help")
        help_module.add_command_help = lambda *a: None
        upload = load_module("reply_upload", ROOT / "userbot/helpers/social_upload.py")
        with patch.dict(sys.modules, {
            "userbot": package,
            "userbot.helpers.social_cache": types.SimpleNamespace(
                replay=AsyncMock(return_value=False), remember=lambda *args: None
            ),
            "userbot.helpers.instagram": instagram,
            "userbot.helpers.social_downloader": downloader,
            "userbot.helpers.social_upload": upload,
            "userbot.plugins.help": help_module,
        }):
            self.module = load_module("reply_video", ROOT / "userbot/plugins/video_dl.py")
        self.module.process_urls = AsyncMock(side_effect=lambda url: url)
        self.source = types.SimpleNamespace(
            id=42, chat=types.SimpleNamespace(id=123), reply_to_message_id=None,
            text="https://instagram.com/p/ABC/", caption=None, edit=AsyncMock(), edit_media=AsyncMock(), delete=AsyncMock(),
        )
        self.status = types.SimpleNamespace(id=99, edit=AsyncMock(), delete=AsyncMock())
        self.bot = types.SimpleNamespace(
            send_message=AsyncMock(return_value=self.status),
            send_video=AsyncMock(), send_photo=AsyncMock(),
            send_media_group=AsyncMock(), send_document=AsyncMock(),
        )

    async def check_upload(self, kind, fallback=False, command=False, reply_to=None):
        """Uploads inherit reply targets and only successful standalone links are deleted."""
        self.source.reply_to_message_id = reply_to
        self.module.download_instagram_photo.return_value = {
            "media_type": kind, "file_path": "media.mp4", "title": "Title",
            "file_paths": ["one.jpg", "two.jpg"], "fallback_image_path": "cover.jpg",
        }
        target = self.source
        if command:
            target = types.SimpleNamespace(reply_to_message=self.source, edit_media=AsyncMock(), delete=AsyncMock())
        if fallback:
            target.edit_media.side_effect = [BadRequest("rejected")] * (2 if kind == "video" else 1) + [object()]
            self.bot.send_media_group.side_effect = BadRequest("rejected")
            self.bot.send_photo.side_effect = BadRequest("rejected")
        with patch("os.path.getsize", return_value=1):
            if command:
                await self.module.download_video_command(self.bot, target)
            else:
                await self.module.video_downloader(self.bot, self.source)
        self.assertIs(self.module.replay.await_args.kwargs["target"], target)
        self.assertEqual("--max-filesize" in self.module.run_process.await_args.args, not command)
        self.bot.send_message.assert_not_awaited()
        if kind == "album":
            target.delete.assert_awaited_once()
            self.bot.send_media_group.assert_awaited_once()
            if fallback:
                self.bot.send_document.assert_awaited()
        else:
            target.delete.assert_not_awaited()
            media = target.edit_media.await_args.args[0]
            self.assertEqual(type(media).__name__.removeprefix("InputMedia").lower(), "document" if fallback else kind)
            self.assertIn("Title", media.caption)

    async def test_automatic_video(self):
        await self.check_upload("video")

    async def test_automatic_photo(self):
        await self.check_upload("photo")

    async def test_automatic_album(self):
        await self.check_upload("album")

    async def test_video_to_photo_to_document(self):
        await self.check_upload("video", fallback=True)

    async def test_album_to_photos_to_documents(self):
        await self.check_upload("album", fallback=True)

    async def test_explicit_command_replies_to_source(self):
        await self.check_upload("video", command=True)

    async def test_link_reply_inherits_target_for_all_media_and_fallbacks(self):
        for kind, fallback in (("video", False), ("photo", False),
                               ("album", False), ("video", True),
                               ("photo", True), ("album", True)):
            with self.subTest(kind=kind, fallback=fallback):
                self.setUp()
                await self.check_upload(kind, fallback=fallback, reply_to=17)

    async def test_explicit_command_keeps_target_when_link_is_reply(self):
        await self.check_upload("video", command=True, reply_to=17)

    async def test_failed_standalone_upload_keeps_source(self):
        self.module.download_instagram_photo.return_value = {
            "media_type": "video", "file_path": "media.mp4", "title": "Title",
        }
        self.source.edit_media.side_effect = BadRequest("rejected")
        with patch("os.path.getsize", return_value=1):
            await self.module.video_downloader(self.bot, self.source)
        self.source.delete.assert_not_awaited()
        self.assertIn("Error:", self.source.edit.await_args.args[0])
