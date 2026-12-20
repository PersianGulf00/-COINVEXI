from aiogram.enums import MessageEntityType
from aiogram.types import MessageEntity

def premium_prefix(text, emoji_id):
    """Return text/entities with the administrator-selected Telegram Premium custom emoji."""
    if not emoji_id:
        return text, None
    fallback='⭐'
    entity=MessageEntity(type=MessageEntityType.CUSTOM_EMOJI,offset=0,
                         length=len(fallback.encode('utf-16-le'))//2,
                         custom_emoji_id=str(emoji_id))
    return fallback+' '+text,[entity]
