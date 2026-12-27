import re,logging
from aiogram import Router,F
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton,ReplyKeyboardMarkup,KeyboardButton,ReplyKeyboardRemove
from bot.database.db import now
from bot.states import Flow
from bot.keyboards.common import menu
from bot.services.emoji import send_text
from bot.services.admin_access import is_allowed,recipients
from bot.services.kyc_storage import store_telegram_photo

router=Router()
log=logging.getLogger(__name__)

def contact_keyboard():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text='📱 اشتراک‌گذاری شماره تماس',request_contact=True)]],resize_keyboard=True,one_time_keyboard=True)

def kyc2_button():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='🛡 درخواست احراز سطح ۲',callback_data='kyc:level2')]])

def review_buttons(request_id):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='✅ تأیید سطح ۲',callback_data=f'kyc:approve:{request_id}'),InlineKeyboardButton(text='❌ رد درخواست',callback_data=f'kyc:reject:{request_id}')]])

async def notify_kyc_admins(bot,admin_ids,request_id):
    sent=0; failed=[]
    text=f'درخواست احراز سطح ۲ #{request_id} ثبت شده است. برای دیدن فهرست، عکس مدرک و بررسی آن وارد /admin ← احراز هویت شوید.'
    for admin_id in admin_ids:
        try:
            await bot.send_message(admin_id,text)
            sent+=1
        except Exception:
            failed.append(admin_id)
            log.exception('KYC notification failed for admin_id=%s request_id=%s',admin_id,request_id)
    return sent,failed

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
    await message.answer('✅ احراز هویت سطح ۱ فعال است. امکان ثبت درخواست شارژ ریالی دارید؛ برداشت برای سطح ۱ غیرفعال است.',reply_markup=await menu(db))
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
    await c.message.answer('یک عکس واضح از کارت بفرست؛ شماره کامل کارت، CVV2 و تاریخ انقضا را حتماً بپوشان. فقط نام دارنده و ۴ رقم آخر دیده شود. شماره کامل کارت را در پیام تایپی هم نفرست؛ برای حفظ امنیت فقط نام کامل و ۴ رقم آخر را نگه می‌داریم. عکس فقط در تلگرام برای ادمین‌ها ارسال می‌شود و در دیتابیس ذخیره نمی‌شود.',reply_markup=ReplyKeyboardRemove())
    await c.answer()

@router.message(Flow.kyc_photo)
async def receive_level2_photo(m,state,db):
    if not m.photo:
        return await m.answer('فقط عکس پوشانده‌شده بفرست؛ شماره کامل، CVV2 و تاریخ انقضا باید پوشیده باشند.')
    u=await db.fetchone('SELECT phone,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    if not u or not u['phone'] or u['kyc_level']>=2:
        await state.clear(); return await m.answer('درخواست سطح ۲ در این وضعیت قابل ثبت نیست.')
    await state.update_data(kyc_photo_file_id=m.photo[-1].file_id)
    await state.set_state(Flow.kyc_cardholder)
    await m.answer('نام و نام خانوادگی دارنده را دقیقاً مطابق کارت بنویس. شماره کارت کامل، CVV2 یا تاریخ انقضا را ارسال نکن.')

@router.message(Flow.kyc_cardholder,lambda m:not (m.text or '').startswith('/'))
async def receive_cardholder_name(m,state):
    name=' '.join((m.text or '').split())
    if not name or len(name)>100 or any(ch.isdigit() for ch in name):
        return await m.answer('نام کامل دارنده کارت را فقط به‌صورت متن و بدون عدد بفرست.')
    await state.update_data(kyc_cardholder_name=name)
    await state.set_state(Flow.kyc_last4)
    await m.answer('فقط ۴ رقم آخر کارت را بفرست (نه شماره کامل کارت).')

@router.message(Flow.kyc_last4,lambda m:not (m.text or '').startswith('/'))
async def receive_card_last4(m,state,db,config):
    last4=re.sub(r'\D','',m.text or '')
    if not re.fullmatch(r'\d{4}',last4): return await m.answer('دقیقاً ۴ رقم آخر کارت را بفرست؛ شماره کامل را نفرست.')
    data=await state.get_data(); photo_id=data.get('kyc_photo_file_id'); name=data.get('kyc_cardholder_name')
    if not photo_id or not name:
        await state.clear(); return await m.answer('فرآیند از دسترس خارج شد؛ از حساب من درخواست احراز را دوباره شروع کن و عکس را مجدداً بفرست.')
    u=await db.fetchone('SELECT phone,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    if not u or not u['phone'] or u['kyc_level']>=2:
        await state.clear(); return await m.answer('درخواست سطح ۲ در این وضعیت قابل ثبت نیست.')
    request_id=await db.create_kyc_request(m.from_user.id)
    if not request_id:
        await state.clear(); return await m.answer('یک درخواست سطح ۲ شما از قبل در انتظار بررسی است.')
    await db.execute('UPDATE users SET bank_cardholder_name=?,bank_card_last4=? WHERE id=?',(name,last4,m.from_user.id))
    await db.execute('UPDATE kyc_requests SET photo_file_id=? WHERE id=?',(photo_id,request_id))
    try:
        await store_telegram_photo(m.bot,db,request_id,photo_id)
    except Exception:
        log.exception('Could not persist KYC photo for request_id=%s',request_id)
        await db.execute("UPDATE kyc_requests SET status='delivery_failed' WHERE id=? AND status='pending'",(request_id,))
        await state.clear()
        return await m.answer('ذخیره امن عکس احراز ناموفق شد؛ درخواست برای بررسی ارسال نشد. لطفاً بعداً عکس پوشانده‌شده را دوباره ارسال کن.')
    admin_ids=await recipients(db,config,'kyc')
    sent,failed=await notify_kyc_admins(m.bot,admin_ids,request_id)
    await state.clear()
    if sent:
        await m.answer(f'درخواست سطح ۲ #{request_id} برای {sent} ادمین ارسال شد. نام دارنده و ۴ رقم آخر نگه‌داری می‌شوند؛ شماره کامل کارت ذخیره نمی‌شود.')
        if failed: log.warning('KYC request %s delivered to %s/%s admins; failed IDs: %s',request_id,sent,len(admin_ids),failed)
        return
    await db.execute("UPDATE kyc_requests SET status='delivery_failed' WHERE id=? AND status='pending'",(request_id,))
    await m.answer('درخواست ثبت شد اما ارسال عکس به هیچ ادمینی موفق نشد. ادمین‌های همکار باید ابتدا به ربات /start بزنند؛ سپس درخواست را دوباره ارسال کن. علت فنی در گزارش سرویس ثبت شده است.')

@router.callback_query(F.data.startswith('kyc:approve:') | F.data.startswith('kyc:reject:'))
async def review_level2(c,db,config,state):
    if not await is_allowed(c.from_user.id,config,db,'kyc'):
        return await c.answer('دسترسی ندارید.',show_alert=True)
    action,raw_id=c.data.split(':')[1:]
    try: request_id=int(raw_id)
    except ValueError: return await c.answer('درخواست نامعتبر است.',show_alert=True)
    approved=action=='approve'
    if not approved:
        await state.set_state(Flow.kyc_reject_reason)
        await state.update_data(kyc_request_id=request_id,kyc_detail_message_id=c.message.message_id if c.message else None,kyc_detail_chat_id=c.message.chat.id if c.message else None)
        await c.message.answer(f'دلیل رد درخواست احراز #{request_id} را بنویس تا برای کاربر ارسال شود. برای لغو /cancel را بزن.')
        await c.answer('لطفاً دلیل را ارسال کن.')
        return
    row=await db.review_kyc_request(request_id,c.from_user.id,True)
    if not row: return await c.answer('درخواست قبلاً بررسی شده یا وجود ندارد.',show_alert=True)
    status='تأیید شد؛ سطح ۲ فعال شد. انتقال وجه همچنان دستی است و ربات تراکنش بانکی خودکار انجام نمی‌دهد.' if approved else 'رد شد. شماره کامل کارت/CVV را ارسال نکن؛ برای راهنمایی با پشتیبانی تماس بگیر.'
    try: await c.bot.send_message(row['user_id'],f'نتیجه درخواست احراز سطح ۲ #{request_id}: {status}')
    except Exception: pass
    try: await c.message.delete()
    except Exception: pass
    from bot.services.kyc_queue import refresh_queue_message
    await refresh_queue_message(c.bot,db,state)
    await state.clear()
    await c.answer('سطح ۲ تأیید شد.' if approved else 'درخواست رد شد.')
