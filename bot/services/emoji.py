def strip_custom_emoji_fallback(text, entities):
    """Extract a Telegram custom emoji entity from a title and remove its fallback text."""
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
