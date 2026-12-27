import re
from aiogram import Router,F
from aiogram.types import CallbackQuery,InlineKeyboardMarkup,InlineKeyboardButton,ReplyKeyboardMarkup,KeyboardButton,ReplyKeyboardRemove
from bot.filters.menu import MenuButton
from bot.keyboards.common import premium,admin_order
from bot.states import Flow
from bot.database.db import now
from bot.services.admin_access import recipients
from bot.services.pricing import round_to_thousand,selling_price
from bot.services.star_gifts import load_star_gifts
from bot.services.order_prompts import send_prompt

router=Router()

def is_username_item(item): return item=='STARS'
def is_premium_item(item): return item.startswith('PREMIUM_')
def recipient_keyboard():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text='👤 برای خودم',style='success')],[KeyboardButton(text='🆔 وارد کردن آیدی دیگر',style='primary')]],resize_keyboard=True,one_time_keyboard=True)

def payment_keyboard(wallet_label='💳 پرداخت از کیف پول',manual_label='🏦 پرداخت دستی / ارسال رسید',wallet_emoji=None,manual_emoji=None):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=wallet_label,callback_data='orderpay:wallet',icon_custom_emoji_id=wallet_emoji or None)],[InlineKeyboardButton(text=manual_label,callback_data='orderpay:manual',icon_custom_emoji_id=manual_emoji or None)]])

async def configured_payment_keyboard(db):
    wallet=await db.fetchone("SELECT value FROM settings WHERE key='order_wallet_button'")
    manual=await db.fetchone("SELECT value FROM settings WHERE key='order_manual_button'")
    wallet_emoji=await db.fetchone("SELECT value FROM settings WHERE key='order_wallet_button_emoji'")
    manual_emoji=await db.fetchone("SELECT value FROM settings WHERE key='order_manual_button_emoji'")
    return payment_keyboard(wallet['value'] if wallet and wallet['value'] else '💳 پرداخت از کیف پول',manual['value'] if manual and manual['value'] else '🏦 پرداخت دستی / ارسال رسید',wallet_emoji['value'] if wallet_emoji else None,manual_emoji['value'] if manual_emoji else None)

@router.message(MenuButton('star_gift'))
async def show_star_gifts(m,db):
    stars=await db.price('STARS')
    if not stars or not stars['buy_enabled']:
        return await m.answer('فروش گیفت استارزی فعلاً غیرفعال است.')
    gifts=await load_star_gifts(db)
    if not gifts: return await m.answer('فعلاً گیفتی برای فروش ثبت نشده است.')
    rows=[[InlineKeyboardButton(text=f"{g['name']} · {int(g['stars'])} ⭐",callback_data=f"gift:select:{g['key']}")] for g in gifts]
    await m.answer('🎁 گیفت‌های تلگرام\nقیمت هر هدیه برحسب Stars است و معادل ریالی با نرخ جاری محاسبه می‌شود. ارسال پس از بررسی ادمین دستی است.',reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))

@router.callback_query(F.data.startswith('gift:select:'))
async def select_star_gift(c,state,db):
    key=c.data.rsplit(':',1)[-1]; gift=next((g for g in await load_star_gifts(db) if g['key']==key),None); stars=await db.price('STARS')
    if not gift or not stars or not stars['buy_enabled']:
        return await c.answer('این هدیه فعلاً در دسترس نیست.',show_alert=True)
    unit=round_to_thousand(int(gift['stars'])*selling_price(stars))
    await state.update_data(item=gift['item'],unit=unit,quantity=1,gift_stars=int(gift['stars']),gift_name=gift['name'])
    await state.set_state(Flow.star_gift_username)
    await c.message.answer(f"{gift['name']} · {gift['stars']} ⭐\nیوزرنیم تلگرام گیرنده را با یا بدون @ بفرست. معادل ریالی: {unit:,.0f} ریال.")
    await c.answer()

@router.message(Flow.star_gift_username,lambda m:not (m.text or '').startswith('/'))
async def star_gift_username(m,state):
    username=(m.text or '').strip().lstrip('@')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}',username):
        return await m.answer('یوزرنیم معتبر تلگرام را بفرست (۵ تا ۳۲ نویسه؛ بدون لینک).')
    await state.update_data(target_username='@'+username,quantity=1)
    await state.set_state(Flow.star_gift_sender)
    kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='نمایش آیدی فرستنده',callback_data='gift:sender:visible')],[InlineKeyboardButton(text='ارسال ناشناس',callback_data='gift:sender:anonymous')]])
    await m.answer('هدیه از طرف چه کسی ارسال شود؟',reply_markup=kb)

@router.callback_query(F.data.startswith('gift:sender:'))
async def choose_gift_sender(c,state):
    mode=c.data.rsplit(':',1)[-1]
    if mode not in ('visible','anonymous'): return await c.answer('گزینه نامعتبر است.',show_alert=True)
    await state.update_data(gift_sender_mode=mode)
    await state.set_state(Flow.star_gift_message)
    kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='بدون متن',callback_data='gift:note:none')],[InlineKeyboardButton(text='نوشتن متن دلخواه',callback_data='gift:note:custom')]])
    await c.message.answer('برای هدیه پیامی می‌خواهی؟',reply_markup=kb)
    await c.answer()

async def finish_star_gift_checkout(message,state,db,data):
    data['total']=round_to_thousand(data['unit'])
    await state.update_data(**data); await state.set_state(Flow.details)
    sender='نمایش آیدی فرستنده' if data.get('gift_sender_mode')=='visible' else 'ناشناس'
    note=data.get('gift_note') or 'بدون متن'
    target=f"\nیوزرنیم گیرنده: {data['target_username']}\nفرستنده: {sender}\nمتن هدیه: {note}"
    await send_prompt(message,db,'order_checkout',{'item':f"{data['gift_name']} ({data['gift_stars']} ⭐)",'target':target,'total':f"{data['total']:,.0f}"},reply_markup=await configured_payment_keyboard(db))

@router.callback_query(F.data.startswith('gift:note:'))
async def choose_gift_note(c,state,db):
    mode=c.data.rsplit(':',1)[-1]
    data=await state.get_data()
    if mode=='none':
        data['gift_note']=''
        await finish_star_gift_checkout(c.message,state,db,data)
    elif mode=='custom':
        data['gift_waiting_note']=True
        await state.update_data(**data)
        await c.message.answer('متن دلخواه هدیه را بفرست (حداکثر ۲۰۰ نویسه).')
    else: return await c.answer('گزینه نامعتبر است.',show_alert=True)
    await c.answer()

@router.message(Flow.star_gift_message,lambda m:not (m.text or '').startswith('/'))
async def star_gift_custom_message(m,state,db):
    data=await state.get_data()
    if not data.get('gift_waiting_note'): return await m.answer('ابتدا یکی از گزینه‌های متن هدیه را انتخاب کن.')
    note=(m.text or '').strip()
    if not note: return await m.answer('متن دلخواه را به‌صورت پیام متنی بفرست یا گزینه بدون متن را انتخاب کن.')
    if len(note)>200: return await m.answer('متن هدیه حداکثر ۲۰۰ نویسه باشد.')
    data.update(gift_note=note,gift_waiting_note=False)
    await finish_star_gift_checkout(m,state,db,data)

@router.callback_query(F.data=='premium')
async def premium_cb(c):
    await c.message.answer('مدت اشتراک را انتخاب کن:',reply_markup=premium()); await c.answer()

@router.callback_query(F.data.startswith('buy:'))
async def choose(c,state,db):
    item=c.data.split(':',1)[1]; p=await db.price(item)
    if not p or not p['buy_enabled']: return await c.answer('فروش این محصول فعلاً غیرفعال است',show_alert=True)
    profile=c.from_user.username
    unit=round_to_thousand(float(p['override'] if p['override'] is not None else p['price'])*(1+float(p['markup'])/100))
    await state.update_data(item=item,unit=unit,profile_username=profile)
    if is_premium_item(item):
        await state.set_state(Flow.premium_recipient)
        await send_prompt(c.message,db,'premium_recipient',reply_markup=recipient_keyboard())
        await c.answer(); return
    if is_username_item(item):
        if not profile: return await c.answer('برای سفارش استارز ابتدا در تنظیمات تلگرام Username انتخاب کن.',show_alert=True)
        await state.set_state(Flow.order_username)
        await send_prompt(c.message,db,'order_quantity')
        await c.message.answer(f'یوزرنیم خودت را بفرست: @{profile}. باید با پروفایل تلگرامت مطابقت داشته باشد.')
    elif item=='TON':
        await state.set_state(Flow.order_ton_address)
        await c.message.answer('آدرس عمومی کیف پول TON که می‌خواهی تون به آن ارسال شود را بفرست. شبکه TON و آدرس را با دقت بررسی کن؛ انتقال نهایی دستی و پس از تأیید سفارش انجام می‌شود.')
    else:
        await state.set_state(Flow.quantity)
        await send_prompt(c.message,db,'order_quantity')
    await c.answer()

async def premium_payment_prompt(message,user_id,state,db,target_id):
    data=await state.get_data(); card=await db.fetchone('SELECT card_number,holder_name FROM payment_cards WHERE active=1 ORDER BY id DESC LIMIT 1')
    if not card:
        await state.clear(); return await message.answer('کارت پرداخت هنوز توسط مدیریت ثبت نشده است. بعداً دوباره تلاش کن یا با پشتیبانی تماس بگیر.',reply_markup=ReplyKeyboardRemove())
    total=round_to_thousand(float(data['unit'])); data.update(target_user_id=int(target_id),quantity=1,total=total,premium_order=True)
    await state.update_data(**data); await state.set_state(Flow.order_receipt)
    item_name={'PREMIUM_3M':'۳ ماهه','PREMIUM_6M':'۶ ماهه','PREMIUM_12M':'۱۲ ماهه'}.get(data['item'],data['item'])
    await send_prompt(message,db,'premium_payment',{'period':item_name,'target':target_id,'total':f'{total:,.0f}','card':card['card_number'],'holder':card['holder_name']},reply_markup=ReplyKeyboardRemove())

@router.message(Flow.premium_recipient,F.text=='👤 برای خودم')
async def premium_for_self(m,state,db):
    await premium_payment_prompt(m,m.from_user.id,state,db,m.from_user.id)

@router.message(Flow.premium_recipient,F.text=='🆔 وارد کردن آیدی دیگر')
async def premium_for_other(m,state):
    await state.set_state(Flow.premium_target_id)
    await m.answer('آیدی عددی تلگرامِ گیرنده را بفرست:',reply_markup=ReplyKeyboardRemove())

@router.message(Flow.premium_target_id,lambda m:not (m.text or '').startswith('/'))
async def premium_target(m,state,db):
    value=(m.text or '').strip()
    if not re.fullmatch(r'\d{5,15}',value): return await m.answer('آیدی باید فقط عدد و بین ۵ تا ۱۵ رقم باشد.')
    await premium_payment_prompt(m,m.from_user.id,state,db,int(value))

@router.message(Flow.order_username,lambda m:not (m.text or '').startswith('/'))
async def order_username(m,state):
    entered=(m.text or '').strip().lstrip('@'); data=await state.get_data(); expected=(data.get('profile_username') or '').lower()
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}',entered) or entered.lower()!=expected:
        return await m.answer(f'یوزرنیم باید دقیقاً یوزرنیم حساب خودت باشد: @{data.get("profile_username")}. اگر تغییرش دادی /start بزن و سفارش را دوباره آغاز کن.')
    await state.update_data(target_username='@'+entered); await state.set_state(Flow.quantity)
    await m.answer('یوزرنیم ثبت شد. مقدار موردنظر را به‌صورت عددی بفرست.')

@router.message(Flow.order_ton_address,lambda m:not (m.text or '').startswith('/'))
async def order_ton_address(m,state,db):
    address=(m.text or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9:_-]{30,100}',address):
        return await m.answer('آدرس عمومی TON معتبر به نظر نمی‌رسد؛ آدرس کامل کیف پول را بدون فاصله بفرست.')
    await state.update_data(target_wallet_address=address)
    await state.set_state(Flow.quantity)
    await send_prompt(m,db,'order_quantity')

@router.message(Flow.quantity,lambda m:not (m.text or '').startswith('/'))
async def quantity(m,state,db):
    try: q=float((m.text or '').replace(',',''))
    except (ValueError,TypeError): return await m.answer('مقدار عددی ارسال کنید.')
    data=await state.get_data()
    if data.get('item')=='STARS' and q<50: return await m.answer('حداقل سفارش تلگرام استارز ۵۰ عدد است.')
    if data.get('item')=='TON' and q<0.1: return await m.answer('حداقل سفارش تون ۰٫۱ TON است.')
    if not 0<q<=1000000: return await m.answer('مقدار باید مثبت و حداکثر ۱٬۰۰۰٬۰۰۰ باشد.')
    total=round_to_thousand(q*data['unit'])
    await state.update_data(quantity=q,total=total); await state.set_state(Flow.details)
    target=(f"\nیوزرنیم سفارش: {data['target_username']}" if data.get('target_username') else '')
    if data.get('target_wallet_address'): target+=f"\nآدرس کیف پول مقصد: {data['target_wallet_address']}"
    values={'item':data.get('gift_name',data['item']),'target':target,'total':f'{total:,.0f}'}
    markup=await configured_payment_keyboard(db)
    try: await send_prompt(m,db,'order_checkout',values,reply_markup=markup)
    except Exception as exc:
        from aiogram.exceptions import TelegramBadRequest
        if not isinstance(exc,TelegramBadRequest) or not any(button.icon_custom_emoji_id for row in markup.inline_keyboard for button in row): raise
        await send_prompt(m,db,'order_checkout',values,reply_markup=payment_keyboard(markup.inline_keyboard[0][0].text,markup.inline_keyboard[1][0].text))

async def submit_order(message,user_id,state,db,config,data,method,details,receipt=None):
    if data.get('target_wallet_address'):
        details=f"آدرس مقصد TON: {data['target_wallet_address']} | {details}"
    if data.get('target_username'):
        details=f"یوزرنیم گیرنده: {data['target_username']} | {details}"
    if data.get('gift_stars'):
        sender='نمایش آیدی فرستنده' if data.get('gift_sender_mode')=='visible' else 'ناشناس'
        details=f"قیمت گیفت: {data['gift_stars']} Stars | فرستنده: {sender} | متن هدیه: {data.get('gift_note') or 'بدون متن'} | {details}"
    user=await db.fetchone('SELECT full_name,username,phone,kyc_level,balance,bank_cardholder_name,bank_card_last4 FROM users WHERE id=?',(user_id,))
    if method=='wallet':
        oid=await db.create_wallet_purchase(user_id,data['item'],data['quantity'],data['unit'],data['total'],details)
        if oid=='kyc':
            await message.answer('پرداخت با کیف پول فقط برای حساب‌های احرازشده سطح ۲ فعال است.')
            return None
        if oid=='balance':
            await message.answer(f"موجودی کیف پول کافی نیست. موجودی شما {float((user or {}).get('balance') or 0):,.0f} ریال است و مبلغ سفارش {float(data['total']):,.0f} ریال.")
            return None
    else:
        oid=await db.create_order(user_id,'purchase',data['item'],data['quantity'],data['unit'],data['total'],method,details)
    if method=='wallet':
        await message.answer(f'✅ سفارش #{oid} ثبت شد؛ مبلغ {float(data["total"]):,.0f} ریال از کیف پول کسر شد و سفارش در صف بررسی و آماده‌سازی قرار گرفت. در صورت رد سفارش، مبلغ به کیف پول برمی‌گردد.')
    else:
        await message.answer(f'✅ سفارش #{oid} ثبت شد و در صف بررسی و آماده‌سازی قرار گرفت. پس از شروع رسیدگی، نتیجه به شما اطلاع داده می‌شود.')
    await state.clear()
    names={'STARS':'تلگرام استارز','PREMIUM_3M':'تلگرام پرمیوم ۳ماهه','PREMIUM_6M':'تلگرام پرمیوم ۶ماهه','PREMIUM_12M':'تلگرام پرمیوم ۱۲ماهه','TON':'TON','TRX':'TRX'}
    names.update({gift['item']:gift['name'] for gift in await load_star_gifts(db)})
    buyer=user['full_name'] if user else str(user_id)
    handle='@'+user['username'] if user and user['username'] else 'ندارد'
    caption=(f'🧾 سفارش جدید #{oid}\n\n👤 نام: {buyer}\n🆔 شناسه عددی کاربر: {user_id}\n'
             f'🔗 یوزرنیم پروفایل: {handle}\n🎯 آیدی عددی گیرنده: {data.get("target_user_id") or "—"}\n🎯 یوزرنیم سفارش: {data.get("target_username") or "—"}\n🔐 آدرس کیف پول مقصد TON: {data.get("target_wallet_address") or "—"}\n'
             f'📦 محصول: {names.get(data["item"],data["item"])}\n🔢 تعداد: {data["quantity"]:g}\n⭐ قیمت گیفت: {str(data.get("gift_stars", "—"))} Stars\n🎭 فرستنده: {"نمایش آیدی" if data.get("gift_sender_mode")=="visible" else "ناشناس" if data.get("gift_sender_mode") else "—"}\n💌 متن هدیه: {data.get("gift_note") or "بدون متن"}\n'
             f'💰 مبلغ: {data["total"]:,.0f} ریال\n💳 پرداخت: {"کیف پول" if method=="wallet" else "دستی / رسید پیوست"}\n'
             f'🛡 احراز: سطح {user["kyc_level"] if user else 0}\n📱 تلفن تأییدشده: {user["phone"] if user and user["phone"] else "ندارد"}\n'
             f'💳 دارنده کارت احراز: {user["bank_cardholder_name"] if user and user["bank_cardholder_name"] else "ثبت نشده"} | ۴ رقم آخر: {user["bank_card_last4"] if user and user["bank_card_last4"] else "ندارد"}\n'
             f'📝 توضیح: {details or "—"}\n🕓 زمان ثبت: {now()}')
    for admin_id in await recipients(db,config,'orders'):
        try:
            if receipt and receipt.photo:
                await message.bot.send_photo(admin_id,receipt.photo[-1].file_id,caption=caption[:1020],reply_markup=admin_order(oid))
            elif receipt and receipt.document:
                await message.bot.send_document(admin_id,receipt.document.file_id,caption=caption[:1020],reply_markup=admin_order(oid))
            else:
                await message.bot.send_message(admin_id,caption,reply_markup=admin_order(oid))
        except Exception:
            import logging
            logging.getLogger(__name__).exception('ارسال اعلان سفارش/رسید یکپارچه به ادمین ناموفق بود')

@router.callback_query(F.data.in_({'orderpay:wallet','orderpay:manual'}))
async def choose_payment(c,state,db,config):
    data=await state.get_data()
    if not data.get('item') or not data.get('total'):
        await c.answer('مرحله سفارش منقضی شده؛ دوباره محصول را انتخاب کن.',show_alert=True); return
    if c.data=='orderpay:wallet':
        oid=await submit_order(c.message,c.from_user.id,state,db,config,data,'wallet','پرداخت از کیف پول')
        if not oid: return await c.answer('سفارش ثبت نشد؛ پیام ربات را بررسی کنید.',show_alert=True)
        return await c.answer('سفارش ثبت شد؛ مبلغ از کیف پول کسر شد.')
    card=await db.fetchone('SELECT card_number,holder_name FROM payment_cards WHERE active=1 ORDER BY id DESC LIMIT 1')
    if not card: return await c.answer('کارت پرداخت هنوز در پنل وب ثبت و فعال نشده است.',show_alert=True)
    await state.set_state(Flow.order_receipt)
    await send_prompt(c.message,db,'order_payment',{'total':f"{data['total']:,.0f}",'card':card['card_number'],'holder':card['holder_name']},reply_markup=ReplyKeyboardRemove())
    await c.answer()

@router.message(Flow.order_receipt,lambda m:not (m.text or '').startswith('/'))
async def order_receipt(m,state,db,config):
    data=await state.get_data()
    if data.get('premium_order') and not (m.photo or m.document): return await m.answer('برای ثبت سفارش پرمیوم فقط عکس یا فایل رسید پرداخت را ارسال کن؛ روش پرداخت یا مبلغ را دوباره ننویس.')
    if not (m.photo or m.document or m.text): return await m.answer('عکس رسید یا فایل پرداخت را بفرست.')
    receipt_text=(m.caption or m.text or 'رسید پیوست').strip()
    details=(f"شناسه مقصد تلگرام: {data['target_user_id']} | رسید: {receipt_text}" if data.get('premium_order') else receipt_text)
    await submit_order(m,m.from_user.id,state,db,config,data,'manual',details,receipt=m if (m.photo or m.document) else None)
