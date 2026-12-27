import json,re
from aiogram.types import MessageEntity
from aiogram.exceptions import TelegramBadRequest
from bot.services.pricing import selling_price

NAMES={'TON':'تون / گرام','TRX':'ترون','STARS':'تلگرام استارز','PREMIUM_3M':'تلگرام پرمیوم سه‌ماهه','PREMIUM_6M':'تلگرام پرمیوم شش‌ماهه','PREMIUM_12M':'تلگرام پرمیوم دوازده‌ماهه'}
COMMANDS={'TON':'/ton','TRX':'/trx','STARS':'/stars','PREMIUM_3M':'/premium3m','PREMIUM_6M':'/premium6m','PREMIUM_12M':'/premium12m'}
DEFAULT_DESCRIPTIONS={
 'TON':'خرید TON بر اساس نرخ به‌روز بازار محاسبه می‌شود. حداقل مقدار سفارش ۰٫۱ TON است. مبلغ هنگام ثبت ثابت می‌ماند و تحویل پس از بررسی دستی انجام می‌شود.\nقیمت نهایی: {{price}} ریال',
 'TRX':'خرید ترون با نرخ روز بازار. مقدار سفارش و مبلغ نهایی پیش از پرداخت نمایش داده می‌شود؛ بررسی و تحویل با تأیید مدیریت است.\nقیمت نهایی: {{price}} ریال',
 'STARS':'استارز تلگرام برای یوزرنیم ثبت‌شده‌ی خود خریدار سفارش داده می‌شود. حداقل سفارش ۵۰ عدد است و یوزرنیم باید با پروفایل تلگرام مطابقت داشته باشد؛ تحویل پس از بررسی دستی است.\nقیمت هر استارز: {{price}} ریال',
 'PREMIUM_3M':'اشتراک تلگرام پرمیوم سه‌ماهه. آیدی عددی حساب مقصد را انتخاب کنید؛ سفارش و رسید پیش از تحویل توسط مدیریت بررسی می‌شود.\nقیمت نهایی: {{price}} ریال',
 'PREMIUM_6M':'اشتراک تلگرام پرمیوم شش‌ماهه. آیدی عددی حساب مقصد را انتخاب کنید؛ سفارش و رسید پیش از تحویل توسط مدیریت بررسی می‌شود.\nقیمت نهایی: {{price}} ریال',
 'PREMIUM_12M':'اشتراک تلگرام پرمیوم دوازده‌ماهه. آیدی عددی حساب مقصد را انتخاب کنید؛ سفارش و رسید پیش از تحویل توسط مدیریت بررسی می‌شود.\nقیمت نهایی: {{price}} ریال'}

def _units(text): return len(text.encode('utf-16-le'))//2

def _render_price_token(text, price):
    token='{{price}}'; replacement=f'{price:,.0f}'
    matches=list(re.finditer(re.escape(token),text)); rendered=text.replace(token,replacement)
    spans=[]
    for m in matches:
        before=_units(text[:m.start()]); end=_units(text[:m.end()]); spans.append((before,end,_units(replacement)-_units(token)))
    def shift(old_offset): return old_offset+sum(delta for start,end,delta in spans if old_offset>=end)
    return rendered,shift,bool(matches)

async def product_details(db,symbol):
    product=await db.price(symbol)
    if not product: return None
    price=selling_price(product)
    row=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'product_{symbol}_description',))
    description=row['value'] if row else DEFAULT_DESCRIPTIONS.get(symbol,'جزئیات این محصول در پنل مدیریت ثبت نشده است.')
    rendered,shift,has_price=_render_price_token(description,price)
    if not has_price: rendered+=f'\nقیمت نهایی: {price:,.0f} ریال'
    prefix=f"{NAMES.get(symbol,symbol)}\n\n"; text=prefix+rendered; entities=[]
    saved=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'product_{symbol}_entities',))
    if saved:
        try:
            for entity in json.loads(saved['value']):
                offset=shift(int(entity['offset']))
                entities.append(MessageEntity(type='custom_emoji',offset=_units(prefix)+offset,length=int(entity['length']),custom_emoji_id=str(entity['custom_emoji_id'])))
        except (ValueError,TypeError,KeyError): entities=[]
    return {'product':product,'price':price,'text':text,'entities':entities,'description':description,'command':COMMANDS.get(symbol,'')}

async def send_product_text(message,text,entities=None,**kwargs):
    try: return await message.answer(text,entities=entities or None,**kwargs)
    except TelegramBadRequest:
        if not entities: raise
        return await message.answer(text,**kwargs)
