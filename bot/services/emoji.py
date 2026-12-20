from aiogram.enums import MessageEntityType
from aiogram.types import MessageEntity

def premium_prefix(text, emoji_id):
    """Add a registered Telegram custom emoji to outgoing plain text."""
    if not emoji_id: return text, None
    fallback='⭐'
    entity=MessageEntity(type=MessageEntityType.CUSTOM_EMOJI,offset=0,
                         length=len(fallback.encode('utf-16-le'))//2,
                         custom_emoji_id=str(emoji_id))
    return fallback+' '+text,[entity]

def strip_custom_emoji_fallback(text, entities):
    """Remove first custom-emoji fallback from text and return its id for a button icon."""
    entity=next((e for e in (entities or []) if str(e.type)=='custom_emoji' or getattr(e.type,'value',None)=='custom_emoji'),None)
    if not entity or not getattr(entity,'custom_emoji_id',None): return text,None
    def py_index(s, units):
        used=0
        for i,ch in enumerate(s):
            if used>=units: return i
            used+=len(ch.encode('utf-16-le'))//2
        return len(s)
    start=py_index(text,int(entity.offset)); end=py_index(text,int(entity.offset+entity.length))
    return (text[:start]+text[end:]).strip(),str(entity.custom_emoji_id)
