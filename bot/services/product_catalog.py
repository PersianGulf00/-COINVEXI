import json
from aiogram.types import MessageEntity
from bot.services.pricing import selling_price

NAMES={'TON':'تون / گرام','TRX':'ترون','STARS':'تلگرام استارز','PREMIUM_3M':'تلگرام پرمیوم سه‌ماهه','PREMIUM_6M':'تلگرام پرمیوم شش‌ماهه','PREMIUM_12M':'تلگرام پرمیوم دوازده‌ماهه'}
DEFAULT_DESCRIPTIONS={
 'TON':'خرید تون بر اساس نرخ به‌روز بازار محاسبه می‌شود. قیمت نهایی هنگام ثبت سفارش ثابت می‌ماند و تحویل پس از بررسی دستی انجام می‌شود.',
 'TRX':'خرید ترون با نرخ روز بازار. مقدار سفارش و مبلغ نهایی پیش از ارسال رسید نمایش داده می‌شود؛ بررسی و تحویل با تأیید مدیریت است.',
 'STARS':'استارز تلگرام برای یوزرنیم ثبت‌شده‌ی خود خریدار سفارش داده می‌شود. یوزرنیم باید با پروفایل تلگرام مطابقت داشته باشد؛ تحویل پس از بررسی دستی است.',
 'PREMIUM_3M':'اشتراک تلگرام پرمیوم سه‌ماهه. آیدی عددی حساب مقصد را انتخاب کنید؛ سفارش و رسید پیش از تحویل توسط مدیریت بررسی می‌شود.',
 'PREMIUM_6M':'اشتراک تلگرام پرمیوم شش‌ماهه. آیدی عددی حساب مقصد را انتخاب کنید؛ سفارش و رسید پیش از تحویل توسط مدیریت بررسی می‌شود.',
 'PREMIUM_12M':'اشتراک تلگرام پرمیوم دوازده‌ماهه. آیدی عددی حساب مقصد را انتخاب کنید؛ سفارش و رسید پیش از تحویل توسط مدیریت بررسی می‌شود.'}

def _units(text): return len(text.encode('utf-16-le'))//2

async def product_details(db,symbol):
    product=await db.price(symbol)
    if not product: return None
    price=selling_price(product)
    row=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'product_{symbol}_description',))
    description=row['value'].strip() if row and row['value'].strip() else DEFAULT_DESCRIPTIONS.get(symbol,'جزئیات این محصول در پنل مدیریت ثبت نشده است.')
    prefix=f"{NAMES.get(symbol,symbol)}\nقیمت فعلی: {price:,.0f} ریال\n\n"
    text=prefix+description
    entities=[]
    saved=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'product_{symbol}_entities',))
    if saved:
        try:
            for entity in json.loads(saved['value']):
                entities.append(MessageEntity(type='custom_emoji',offset=_units(prefix)+int(entity['offset']),length=int(entity['length']),custom_emoji_id=str(entity['custom_emoji_id'])))
        except (ValueError,TypeError,KeyError): entities=[]
    return {'product':product,'price':price,'text':text,'entities':entities,'description':description}
