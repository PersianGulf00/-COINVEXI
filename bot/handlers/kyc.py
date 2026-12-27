import re
from aiogram import Router,F
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton,ReplyKeyboardMarkup,KeyboardButton,ReplyKeyboardRemove
from bot.database.db import now
from bot.states import Flow
from bot.keyboards.common import menu
from bot.services.emoji import send_text

router=Router()

def contact_keyboard():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text='📱 اشتراک‌گذاری شماره تماس',request_contact=True)]],resize_keyboard=True,one_time_keyboard=True)

def kyc2_button():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='🛡 درخواست احراز سطح ۲',callback_data='kyc:level2')]])

def review_buttons(request_id):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='✅ تأیید سطح ۲',callback_data=f'kyc:approve:{request_id}'),InlineKeyboardButton(text='❌ رد درخواست',callback_data=f'kyc:reject:{request_id}')]])

async def show_onboarding(message,db,user_id):
    row=await db.fetchone('SELECT rules_accepted,phone,kyc_level FROM users WHERE id=?',(user_id,))
    if not row or not row['rules_accepted']:
        terms=await db.fetchone("SELECT value FROM settings WHERE key='rules'")
        text=terms['value'] if terms and terms['value'].strip() else 'برای استفاده از خدمات، قوانین فروشگاه را مطالعه و تأیید کنید. ثبت و بررسی سفارش‌ها دستی است.'
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='✅ قوانین را می‌پذیرم',callback_data='kyc:accept')]])
        await send_text(message,'📜 قوانین و شرایط\n\n'+text,db,'rules',entity_text=text,prefix='📜 قوانین و شرایط\n\n',reply_markup=kb)
        return
    if not row['phone']:
        await message.answer('برای ادامه، شماره تماس ایرانی خود را با دکمه‌ی زیر به‌صورت Contact تلگرام به اشتراک بگذارید. شماره‌های غیرایرانی پذیرفته نمی‌شوند.',reply_markup=contact_keyboard())
        return
    await message.answer('✅ احراز هویت سطح ۱ فعال است. امکان ثبت درخواست شارژ ریالی دارید؛ برداشت برای سطح ۱ غیرفعال است. برای درخواست سطح ۲ از دکمه استفاده کنید.',reply_markup=await menu(db))
    await message.answer('سطح ۲ پس از ارسال مدرک پوشانده‌شده و تأیید دستی ادمین فعال می‌شود.',reply_markup=kyc2_button())

@router.callback_query(F.data=='kyc:accept')
async def accept_rules(c,db):
    await db.execute('UPDATE users SET rules_accepted=1 WHERE id=?',(c.from_user.id,))
    await c.message.answer('قوانین ثبت شد. حالا شماره تماس ایرانی خود را با دکمه‌ی اشتراک‌گذاری بفرستید.',reply_markup=contact_keyboard())
    await c.answer('قوانین پذیرفته شد')

@router.message(F.contact)
async def verify_contact(m,db):
    user=await db.fetchone('SELECT rules_accepted,phone FROM users WHERE id=?',(m.from_user.id,))
    if not user or not user['rules_accepted']:
        return await m.answer('ابتدا /start را بزنید و قوانین را بپذیرید.')
    if not m.contact or m.contact.user_id!=m.from_user.id:
        return await m.answer('لطفاً شماره‌ی خودتان را با دکمه‌ی اشتراک‌گذاری ارسال کنید، نه شماره‌ی مخاطب دیگر.',reply_markup=contact_keyboard())
    digits=re.sub(r'\D','',m.contact.phone_number or '')
    if digits.startswith('0098'): digits=digits[4:]
    elif digits.startswith('98'): digits=digits[2:]
    if digits.startswith('0'): digits=digits[1:]
    if not re.fullmatch(r'9\d{9}',digits):
        return await m.answer('شماره‌ی معتبر موبایل ایران لازم است (۰۹xxxxxxxxx یا +۹۸۹xxxxxxxxx). شماره‌ی غیرایرانی پذیرفته نمی‌شود.',reply_markup=contact_keyboard())
    phone='+98'+digits
    await db.execute('UPDATE users SET phone=?,kyc_level=1 WHERE id=?',(phone,m.from_user.id))
    await m.answer('✅ شماره‌ی ایرانی تأیید شد؛ سطح ۱ فعال است. شارژ ریالی در دسترس است و برداشت تا تأیید سطح ۲ بسته می‌ماند.',reply_markup=ReplyKeyboardRemove())
    await m.answer('منوی خدمات شما:',reply_markup=await menu(db))
    await m.answer('برای درخواست سطح ۲، مدرک بانکی پوشانده‌شده بفرستید.',reply_markup=kyc2_button())

@router.callback_query(F.data=='kyc:level2')
async def request_level2(c,state,db):
    u=await db.fetchone('SELECT rules_accepted,phone,kyc_level FROM users WHERE id=?',(c.from_user.id,))
    if not u or not u['rules_accepted'] or not u['phone']:
        await c.answer('ابتدا قوانین و احراز سطح ۱ را کامل کنید.',show_alert=True); return
    if u['kyc_level']>=2:
        await c.answer('سطح ۲ شما قبلاً تأیید شده است.',show_alert=True); return
    pending=await db.fetchone("SELECT id FROM kyc_requests WHERE user_id=? AND status='pending'",(c.from_user.id,))
    if pending:
        await c.answer('درخواست شما در انتظار بررسی ادمین است.',show_alert=True); return
    await state.set_state(Flow.kyc_photo)
    await c.message.answer('یک عکس واضح از کارت ارسال کن، اما حتماً شماره‌ی کامل کارت، CVV2 و تاریخ انقضا را بپوشان؛ فقط نام صاحب کارت و ۴ رقم آخر دیده شود. عکس فقط برای ادمین‌های مجاز ارسال می‌شود. اطلاعات کامل کارت یا CVV را نفرست.',reply_markup=ReplyKeyboardRemove())
    await c.answer()

@router.message(Flow.kyc_photo)
async def receive_level2_photo(m,state,db,config):
    if not m.photo:
        return await m.answer('فقط عکس کارت پوشانده‌شده پذیرفته می‌شود. شماره کامل، CVV2 و تاریخ انقضا باید پوشیده باشند.')
    u=await db.fetchone('SELECT phone,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    if not u or not u['phone'] or u['kyc_level']>=2:
        await state.clear(); return await m.answer('درخواست سطح ۲ در این وضعیت قابل ثبت نیست.')
    request_id=await db.create_kyc_request(m.from_user.id)
    if not request_id:
        await state.clear(); return await m.answer('یک درخواست سطح ۲ شما از قبل در انتظار بررسی است.')
    await state.clear()
    await m.answer(f'درخواست سطح ۲ با شماره‌ی #{request_id} برای بررسی دستی ارسال شد. تا زمان تأیید، برداشت فعال نمی‌شود.',reply_markup=await menu(db))
    for admin_id in config.admin_ids:
        try:
            await m.bot.send_photo(admin_id,m.photo[-1].file_id,caption=f'درخواست احراز سطح ۲ #{request_id}\nکاربر: {m.from_user.id}\nشماره تأییدشده: {u["phone"]}\nمدرک باید فقط نام و ۴ رقم آخر را نشان دهد.',reply_markup=review_buttons(request_id))
        except Exception:
            # Do not tell the user it was delivered if an administrator could not receive the evidence.
            await db.execute("UPDATE kyc_requests SET status='delivery_failed' WHERE id=? AND status='pending'",(request_id,))
            await m.answer('ارسال امن به ادمین ناموفق شد؛ با پشتیبانی تماس بگیر و عکس را دوباره ارسال نکن.')
            return

@router.callback_query(F.data.startswith('kyc:approve:') | F.data.startswith('kyc:reject:'))
async def review_level2(c,db,config,state):
    if c.from_user.id not in config.admin_ids:
        return await c.answer('دسترسی ندارید.',show_alert=True)
    action,raw_id=c.data.split(':')[1:]
    try: request_id=int(raw_id)
    except ValueError: return await c.answer('درخواست نامعتبر است.',show_alert=True)
    approved=action=='approve'
    if not approved:
        await state.set_state(Flow.kyc_reject_reason)
        await state.update_data(kyc_request_id=request_id)
        await c.message.answer(f'دلیل رد درخواست احراز #{request_id} را بنویس تا برای کاربر ارسال شود. برای لغو /cancel را بزن.')
        await c.answer('لطفاً دلیل را ارسال کن.')
        return
    row=await db.review_kyc_request(request_id,c.from_user.id,True)
    if not row: return await c.answer('درخواست قبلاً بررسی شده یا وجود ندارد.',show_alert=True)
    status='تأیید شد؛ سطح ۲ فعال شد. انتقال وجه همچنان دستی است و ربات تراکنش بانکی خودکار انجام نمی‌دهد.' if approved else 'رد شد. شماره کامل کارت/CVV را ارسال نکن؛ برای راهنمایی با پشتیبانی تماس بگیر.'
    try: await c.bot.send_message(row['user_id'],f'نتیجه درخواست احراز سطح ۲ #{request_id}: {status}')
    except Exception: pass
    try: await c.message.edit_reply_markup(reply_markup=None)
    except Exception: pass
    await c.answer('سطح ۲ تأیید شد.' if approved else 'درخواست رد شد.')
