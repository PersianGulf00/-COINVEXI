import re
from aiogram import Router,F
from aiogram.types import CallbackQuery,InlineKeyboardMarkup,InlineKeyboardButton
from bot.keyboards.common import premium,admin_order
from bot.states import Flow
from bot.database.db import now

router=Router()

def is_username_item(item): return item=='STARS' or item.startswith('PREMIUM_')

def payment_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='💳 پرداخت از کیف پول',callback_data='orderpay:wallet')],[InlineKeyboardButton(text='🏦 پرداخت دستی / ارسال رسید',callback_data='orderpay:manual')]])

@router.callback_query(F.data=='premium')
async def premium_cb(c):
    await c.message.answer('مدت اشتراک را انتخاب کن:',reply_markup=premium()); await c.answer()

@router.callback_query(F.data.startswith('buy:'))
async def choose(c,state,db):
    item=c.data.split(':',1)[1]; p=await db.price(item)
    if not p or not p['buy_enabled']: return await c.answer('فروش این محصول فعلاً غیرفعال است',show_alert=True)
    profile=c.from_user.username
    await state.update_data(item=item,unit=float(p['override'] if p['override'] is not None else p['price'])*(1+float(p['markup'])/100),profile_username=profile)
    if is_username_item(item):
        if not profile: return await c.answer('برای سفارش استارز و پرمیوم ابتدا در تنظیمات تلگرام Username انتخاب کن.',show_alert=True)
        await state.set_state(Flow.order_username)
        await c.message.answer(f'برای ادامه یوزرنیم خودت را با @ بفرست؛ باید با یوزرنیم پروفایل تلگرامت (@{profile}) یکسان باشد.')
    else:
        await state.set_state(Flow.quantity)
        base=float(p['override'] if p['override'] is not None else p['price'])
        await c.message.answer(f'قیمت هر واحد {item}: {base*(1+float(p["markup"])/100):,.0f} ریال. مقدار را بفرستید.')
    await c.answer()

@router.message(Flow.order_username,lambda m:not (m.text or '').startswith('/'))
async def order_username(m,state):
    entered=(m.text or '').strip().lstrip('@'); data=await state.get_data(); expected=(data.get('profile_username') or '').lower()
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}',entered) or entered.lower()!=expected:
        return await m.answer(f'یوزرنیم باید دقیقاً یوزرنیم حساب خودت باشد: @{data.get("profile_username")}. اگر تغییرش دادی /start بزن و سفارش را دوباره آغاز کن.')
    await state.update_data(target_username='@'+entered); await state.set_state(Flow.quantity)
    await m.answer('یوزرنیم ثبت شد. مقدار موردنظر را به‌صورت عددی بفرست.')

@router.message(Flow.quantity,lambda m:not (m.text or '').startswith('/'))
async def quantity(m,state):
    try: q=float((m.text or '').replace(',',''))
    except (ValueError,TypeError): return await m.answer('مقدار عددی ارسال کنید.')
    if not 0<q<=1000000: return await m.answer('مقدار باید بزرگ‌تر از صفر و حداکثر 1,000,000 باشد.')
    data=await state.get_data(); total=round(q*data['unit'])
    await state.update_data(quantity=q,total=total); await state.set_state(Flow.details)
    target=f"\nیوزرنیم سفارش: {data['target_username']}" if data.get('target_username') else ''
    await m.answer(f'محصول: {data["item"]}{target}\nمبلغ نهایی: {total:,.0f} ریال\nروش پرداخت را انتخاب کن:',reply_markup=payment_keyboard())

async def submit_order(message,user_id,state,db,config,data,method,details,receipt=None):
    user=await db.fetchone('SELECT full_name,username,phone,kyc_level FROM users WHERE id=?',(user_id,))
    oid=await db.create_order(user_id,'purchase',data['item'],data['quantity'],data['unit'],data['total'],method,details)
    await message.answer(f'✅ سفارش #{oid} ثبت شد و برای بررسی به مدیریت ارسال شد. نتیجه پس از بررسی اعلام می‌شود.')
    await state.clear()
    names={'STARS':'تلگرام استارز','PREMIUM_3M':'تلگرام پرمیوم ۳ماهه','PREMIUM_6M':'تلگرام پرمیوم ۶ماهه','PREMIUM_12M':'تلگرام پرمیوم ۱۲ماهه','TON':'TON','TRX':'TRX'}
    buyer=user['full_name'] if user else str(user_id)
    handle='@'+user['username'] if user and user['username'] else 'ندارد'
    caption=(f'🧾 سفارش جدید #{oid}\n\n👤 نام: {buyer}\n🆔 شناسه عددی کاربر: {user_id}\n'
             f'🔗 یوزرنیم پروفایل: {handle}\n🎯 یوزرنیم سفارش: {data.get("target_username") or "—"}\n'
             f'📦 محصول: {names.get(data["item"],data["item"])}\n🔢 تعداد: {data["quantity"]:g}\n'
             f'💰 مبلغ: {data["total"]:,.0f} ریال\n💳 پرداخت: {"کیف پول" if method=="wallet" else "دستی / رسید پیوست"}\n'
             f'🛡 احراز: سطح {user["kyc_level"] if user else 0}\n📱 تلفن تأییدشده: {user["phone"] if user and user["phone"] else "ندارد"}\n'
             f'📝 توضیح: {details or "—"}\n🕓 زمان ثبت: {now()}')
    for admin_id in config.admin_ids:
        await message.bot.send_message(admin_id,caption,reply_markup=admin_order(oid))
        if receipt:
            try: await receipt.copy_to(admin_id,caption=f'📎 رسید سفارش #{oid} | کاربر {user_id}')
            except Exception: pass

@router.callback_query(F.data.in_({'orderpay:wallet','orderpay:manual'}))
async def choose_payment(c,state,db,config):
    data=await state.get_data()
    if not data.get('item') or not data.get('total'):
        await c.answer('مرحله سفارش منقضی شده؛ دوباره محصول را انتخاب کن.',show_alert=True); return
    if c.data=='orderpay:wallet':
        await submit_order(c.message,c.from_user.id,state,db,config,data,'wallet','پرداخت از کیف پول')
        return await c.answer('سفارش ثبت شد')
    await state.set_state(Flow.order_receipt)
    info=await db.fetchone("SELECT value FROM settings WHERE key='payment_info'")
    msg='اطلاعات پرداخت:\n'+info['value'] if info and info['value'].strip() else 'اطلاعات پرداخت را از پشتیبانی بگیر.'
    await c.message.answer(msg+'\n\nپس از پرداخت، عکس رسید را همین‌جا بفرست. شماره کارت کامل/CVV را ارسال نکن.')
    await c.answer()

@router.message(Flow.order_receipt,lambda m:not (m.text or '').startswith('/'))
async def order_receipt(m,state,db,config):
    if not (m.photo or m.document or m.text): return await m.answer('عکس رسید، فایل یا توضیح پرداخت را بفرست.')
    data=await state.get_data(); details=(m.caption or m.text or 'رسید پیوست').strip()
    await submit_order(m,m.from_user.id,state,db,config,data,'manual',details,receipt=m if (m.photo or m.document) else None)
