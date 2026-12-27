import json
from aiogram.types import MessageEntity
from aiogram.exceptions import TelegramBadRequest

def _units(text):
    return len(text.encode('utf-16-le'))//2

def strip_custom_emoji_fallback(text, entities):
    entity=next((e for e in (entities or []) if str(e.type)=='custom_emoji' or getattr(e.type,'value',None)=='custom_emoji'),None)
    if not entity or not getattr(entity,'custom_emoji_id',None): return text,None
    raw=text.encode('utf-16-le'); start=entity.offset*2; end=(entity.offset+entity.length)*2
    return (raw[:start]+raw[end:]).decode('utf-16-le').strip(),str(entity.custom_emoji_id)

def custom_entities(text, encoded):
    try:
        rows=json.loads(encoded or '[]'); result=[]
        for e in rows:
            offset=int(e['offset']); length=int(e['length'])
            if offset>=0 and length>0 and offset+length<=_units(text):
                result.append(MessageEntity(type='custom_emoji',offset=offset,length=length,custom_emoji_id=str(e['custom_emoji_id'])))
        return result
    except (ValueError,TypeError,KeyError): return []

async def send_text(message,text,db=None,key=None,entity_text=None,prefix='',**kwargs):
    entities=[]
    if db and key:
        row=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'{key}_entities',))
        if row:
            source=entity_text if entity_text is not None else text
            entities=custom_entities(source,row['value'])
            if prefix:
                for entity in entities: entity.offset+=_units(prefix)
    try: return await message.answer(text,entities=entities or None,**kwargs)
    except TelegramBadRequest:
        if not entities: raise
        return await message.answer(text,**kwargs)

def entities_json(text, entities):
    result=[]
    for e in entities or []:
        kind=getattr(e.type,'value',str(e.type))
        if kind=='custom_emoji' and getattr(e,'custom_emoji_id',None):
            result.append({'offset':int(e.offset),'length':int(e.length),'custom_emoji_id':str(e.custom_emoji_id)})
    return json.dumps(result,ensure_ascii=False)
