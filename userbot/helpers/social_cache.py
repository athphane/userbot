"""Remember successfully delivered Telegram media for repeated social links."""

import logging
from itertools import groupby
from sqlite3 import Error

from pyrogram.enums import ParseMode
from pyrogram.errors import FileIdInvalid, FileReferenceExpired, FileReferenceInvalid
from pyrogram.types import InputMediaDocument, InputMediaVideo, InputMediaPhoto, Message, ReplyParameters

from userbot.database import database

logger = logging.getLogger(__name__)


def remember(url: str, sent: Message | list[Message]) -> None:
    """Save the actual uploaded media, including any document fallbacks."""
    items = []
    for message in sent if isinstance(sent, list) else [sent]:
        if not message or not message.media:
            return
        media = getattr(message, message.media.value)
        items.append(dict(kind=message.media.value, file_id=media.file_id, size=media.file_size,
                          group=message.media_group_id, caption=str(message.caption or "")))
    if items:
        try:
            database()["social_media"].update_one(
                {"url": url}, {"$set": {"items": items}}, upsert=True
            )
        except Error:
            logger.exception("Could not remember social media")


async def replay(url: str, bot, chat_id: int, reply_id: int | None,
                 max_size: int | None = None, target: Message | None = None) -> bool:
    """Reply using Telegram references, preserving album boundaries."""
    try:
        record = database()["social_media"].find_one({"url": url})
    except Error:
        logger.exception("Could not read social media cache")
        return False
    if not record:
        return False
    items = record["items"]
    if max_size and any(i["size"] is None or i["size"] > max_size for i in items):
        return False
    reply = ReplyParameters(message_id=reply_id) if reply_id else None
    delivered = False
    for group, members in groupby(items, key=lambda item: item["group"]):
        try:
            if target is not None and len(items) == 1:
                item = items[0]
                media_type = {"video": InputMediaVideo, "photo": InputMediaPhoto,
                              "document": InputMediaDocument}.get(item.get("kind"))
                if media_type is None:
                    return False
                await target.edit_media(media_type(item["file_id"], caption=item["caption"],
                                                   parse_mode=ParseMode.DISABLED))
            elif group:
                album = [
                    (InputMediaVideo if i["kind"] == "video" else InputMediaPhoto)(
                        i["file_id"], caption=i["caption"], parse_mode=ParseMode.DISABLED
                    )
                    for i in members
                ]
                await bot.send_media_group(chat_id, album, reply_parameters=reply)
            else:
                for item in members:
                    await bot.send_cached_media(chat_id, item["file_id"], caption=item["caption"],
                                                parse_mode=ParseMode.DISABLED, reply_parameters=reply)
                    delivered = True
            delivered = True
        except (FileIdInvalid, FileReferenceExpired, FileReferenceInvalid):
            database()["social_media"].delete_one({"url": url, "items": items})
            if delivered:
                raise
            return False
    if delivered and target is not None and len(items) > 1:
        await target.delete()
    return delivered
