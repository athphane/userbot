"""Shared Instagram album uploads."""

from pyrogram.enums import ParseMode
from pyrogram.errors import BadRequest
from pyrogram.types import InputMediaVideo, InputMediaDocument, Message, InputMediaPhoto, ReplyParameters


async def send_album(bot, chat_id, reply_id, file_paths, caption):
    """Send ordered albums of up to ten photos and videos, with one caption per post."""
    sent = []
    for start in range(0, len(file_paths), 10):
        batch = file_paths[start:start + 10]
        batch_caption = caption if start == 0 else ""
        if len(batch) == 1:
            sent.append(await send_item(bot, chat_id, reply_id, batch[0], batch_caption))
            continue
        try:
            sent.extend(await bot.send_media_group(chat_id, [
                (InputMediaVideo if path.endswith(".mp4") else InputMediaPhoto)(
                    path, caption=batch_caption if index == 0 else "",
                    parse_mode=ParseMode.DISABLED,
                )
                for index, path in enumerate(batch)
            ], reply_parameters=ReplyParameters(message_id=reply_id) if reply_id else None))
        except BadRequest:
            # Preserve the existing document fallback for rejected media.
            for index, path in enumerate(batch):
                sent.append(await send_item(bot, chat_id, reply_id, path, batch_caption if index == 0 else ""))
    return sent


async def send_item(bot, chat_id, reply_id, path, caption):
    """Fall back to the original document for rejected media."""
    options = dict(caption=caption, parse_mode=ParseMode.DISABLED,
                   reply_parameters=ReplyParameters(message_id=reply_id) if reply_id else None)
    try:
        if path.endswith(".mp4"):
            return await bot.send_video(chat_id, path, supports_streaming=True, **options)
        return await bot.send_photo(chat_id, path, **options)
    except BadRequest:
        return await bot.send_document(chat_id, path, **options)


async def edit_photo(target: Message, path: str, caption: str) -> Message:
    """Edit the image into the target, with a document fallback."""
    try:
        return await target.edit_media(InputMediaPhoto(path, caption=caption, parse_mode=ParseMode.DISABLED))
    except BadRequest:
        return await target.edit_media(InputMediaDocument(path, caption=caption, parse_mode=ParseMode.DISABLED))


async def edit_video(target: Message, path: str, caption: str) -> Message:
    """Edit a streamable video into the target."""
    return await target.edit_media(InputMediaVideo(path, caption=caption, supports_streaming=True,
                                     parse_mode=ParseMode.DISABLED,
                ))
