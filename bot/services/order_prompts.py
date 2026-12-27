import re
from bot.services.emoji import custom_entities

DEFAULTS={
 'order_warning':'⚠️ توجه:\n- پیش از ثبت سفارش، مقدار و قیمت را بررسی کنید.\n- مسئولیت صحت آدرس کیف پول مقصد بر عهده مشتری است.\n- تراکنش‌های مشکوک یا دارای منشأ غیرقانونی پذیرفته نمی‌شوند.\n- برای بررسی امنیتی ممکن است مدارک احراز هویت درخواست شود.\n\nCOINVEXI | Security • Trust • Transparency',
 'order_quantity':'مقدار موردنظر را به‌صورت عددی بفرست.',
 'order_checkout':'محصول: {item}{target}\nمبلغ نهایی: {total} ریال\nروش پرداخت را انتخاب کن:',
 'premium_recipient':'اشتراک برای چه کسی است؟ «برای خودم» آیدی عددی همین حساب را خودکار ثبت می‌کند؛ برای شخص دیگر، گزینه‌ی واردکردن آیدی را بزن.',
 'premium_payment':'🛒 سفارش تلگرام پرمیوم {period}\nشناسه مقصد: {target}\n\nمبلغ قابل پرداخت: {total} ریال\nشماره کارت: {card}\nبه نام: {holder}\n\nپس از پرداخت، فقط عکس یا فایل رسید را همین‌جا ارسال کن.',
 'order_payment':'مبلغ قابل پرداخت: {total} ریال\nشماره کارت: {card}\nبه نام: {holder}\n\nپس از پرداخت، عکس یا فایل رسید را همین‌جا بفرست.',
 'order_wallet_button':'💳 پرداخت از کیف پول',
 'order_manual_button':'🏦 پرداخت دستی / ارسال رسید'
}

def _units(s): return len(s.encode('utf-16-le'))//2

async def get_prompt(db,key,values=None):
    row=await db.fetchone('SELECT value FROM settings WHERE key=?',(key,))
    template=(row['value'] if row and row['value'] else DEFAULTS[key])
    values=values or {}
    pattern=re.compile(r'\{([a-z_]+)\}')
    rendered=pattern.sub(lambda m:str(values.get(m.group(1),m.group(0))),template)
    entrow=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'{key}_entities',))
    entities=[]
    if entrow:
        for e in custom_entities(template,entrow['value']):
            char_offset=len(template.encode('utf-16-le')[:e.offset*2].decode('utf-16-le'))
            shift=0
            for match in pattern.finditer(template):
                if match.end() <= char_offset:
                    replacement=str(values.get(match.group(1),match.group(0)))
                    shift += _units(replacement)-_units(match.group(0))
            e.offset+=shift
            entities.append(e)
    return rendered,entities

async def send_prompt(message,db,key,values=None,**kwargs):
    text,entities=await get_prompt(db,key,values)
    try: return await message.answer(text,entities=entities or None,**kwargs)
    except Exception:
        if not entities: raise
        return await message.answer(text,**kwargs)
