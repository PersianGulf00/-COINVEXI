import re,html
from aiogram import Router,F
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
from bot.keyboards.common import wallet,admin_order
from bot.states import Flow
from bot.database.db import now
from bot.services.admin_access import recipients
from bot.filters.menu import MenuButton
router=Router()

@router.message(MenuButton("wallet"))
async def show(m,db):
    u=await db.fetchone("SELECT balance,ton_balance,kyc_level,full_name,username FROM users WHERE id=?",(m.from_user.id,))
    stats=await db.fetchone("SELECT COUNT(*) AS purchases,COALESCE(SUM(total),0) AS spent FROM orders WHERE user_id=? AND kind='purchase' AND status='approved'",(m.from_user.id,))
    username='@'+u['username'] if u['username'] else 'تنظیم نشده'
    level=int(u['kyc_level'] or 0)
    text=(f"<b>💼 کیف پول COINVEXI</b>\n"
          f"سلام {html.escape(u['full_name'])} 👋\n"
          f"🆔 <code>{m.from_user.id}</code>  ·  🔗 {html.escape(username)}\n"
          f"🛡 سطح احراز: <b>{level}</b>\n"
          f"━━━━━━━━━━━━━━━━━━\n"
          f"💵 موجودی ریالی\n<b>{u['balance']:,.0f} ریال</b>\n\n"
          f"💎 موجودی TON\n<b>{u['ton_balance']:,.6f} TON</b>\n"
          f"━━━━━━━━━━━━━━━━━━\n"
          f"🛍 خریدهای موفق: <b>{stats['purchases']}</b>\n"
          f"💳 مجموع خرید موفق: <b>{stats['spent']:,.0f} ریال</b>")
    await m.answer(text,parse_mode='HTML',reply_markup=wallet(level))

@router.callback_query(F.data=="history")
async def history(c,db):
    rows=await db.fetchall("SELECT kind,amount,balance_after,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 15",(c.from_user.id,))
    await c.message.answer("\n".join(f"{x['created_at']} | {x['kind']} | {x['amount']:+,.0f} ریال | مانده {x['balance_after']:,.0f} ریال" for x in rows) or "تراکنشی ثبت نشده است."); await c.answer()

@router.callback_query(F.data.in_({'topup','topup:menu'}))
async def topup_menu(c,db):
    kb=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='شارژ ریالی با کارت بانکی',callback_data='topup:fiat')],
        [InlineKeyboardButton(text='واریز TON',callback_data='topup:ton')]
    ])
    await c.message.answer('روش شارژ کیف پول را انتخاب کن:',reply_markup=kb); await c.answer()

@router.callback_query(F.data=='topup:fiat')
async def topup_start(c,state,db):
    user=await db.fetchone('SELECT kyc_level FROM users WHERE id=?',(c.from_user.id,))
    if not user or user['kyc_level']<1: return await c.answer('ابتدا احراز سطح ۱ را کامل کنید.',show_alert=True)
    card=await db.fetchone('SELECT card_number,holder_name FROM payment_cards WHERE active=1 ORDER BY id DESC LIMIT 1')
    if not card: return await c.answer('کارت پرداخت هنوز در پنل وب ثبت و فعال نشده است.',show_alert=True)
    await state.set_state(Flow.topup)
    await c.message.answer(f"کارت شارژ ریالی:\nشماره کارت: {card['card_number']}\nبه نام: {card['holder_name']}\n\nمبلغ شارژ را به ریال وارد کن (عدد صحیح).")
    await c.answer()

@router.callback_query(F.data=='topup:ton')
async def ton_topup_start(c,state,db):
    user=await db.fetchone('SELECT kyc_level FROM users WHERE id=?',(c.from_user.id,))
    if not user or user['kyc_level']<1: return await c.answer('ابتدا احراز سطح ۱ را کامل کنید.',show_alert=True)
    row=await db.fetchone("SELECT value FROM settings WHERE key='ton_wallet_address'")
    if not row or not row['value'].strip(): return await c.answer('آدرس دریافت TON هنوز توسط مدیریت تنظیم نشده است.',show_alert=True)
    await state.set_state(Flow.ton_topup_amount)
    await c.message.answer(f"برای واریز TON از این آدرس استفاده کن:\n{row['value']}\n\nپس از ارسال تراکنش، مقدار TON را بنویس.")
    await c.answer()

@router.message(Flow.ton_topup_amount,lambda m:not (m.text or '').startswith('/'))
async def ton_topup_amount(m,state):
    try: amount=float((m.text or '').replace(',','').strip())
    except ValueError: return await m.answer('مقدار TON را به‌صورت عددی بفرست.')
    if amount<=0 or amount>1000000: return await m.answer('مقدار باید بیشتر از صفر و حداکثر ۱٬۰۰۰٬۰۰۰ TON باشد.')
    await state.update_data(ton_amount=amount); await state.set_state(Flow.ton_topup_txid)
    await m.answer('شناسه تراکنش (TXID) را بفرست. واریز تا بررسی دستی ادمین به موجودی اضافه نمی‌شود.')

@router.message(Flow.ton_topup_txid,lambda m:not (m.text or '').startswith('/'))
async def ton_topup_txid(m,state,db,config):
    txid=(m.text or '').strip()
    if not 8<=len(txid)<=180: return await m.answer('TXID معتبر را بفرست (۸ تا ۱۸۰ نویسه).')
    data=await state.get_data(); amount=float(data['ton_amount'])
    oid=await db.create_order(m.from_user.id,'crypto_deposit','TON',amount,1,amount,'manual',txid)
    await state.clear(); await m.answer(f'درخواست واریز #{oid} برای بررسی دستی ثبت شد؛ تا تأیید ادمین TON به موجودی اضافه نمی‌شود.')
    u=await db.fetchone('SELECT username,full_name FROM users WHERE id=?',(m.from_user.id,)); username='@'+u['username'] if u and u['username'] else 'ندارد'
    summary=(f'💎 درخواست واریز TON #{oid}\nکاربر: {u["full_name"] if u else m.from_user.full_name}\n'
             f'شناسه کاربر: {m.from_user.id} | یوزرنیم: {username}\nمقدار: {amount:g} TON\nTXID: {txid}\n'
             'تأیید فقط پس از بررسی تراکنش در شبکه انجام شود.')
    for admin in await recipients(db,config,'wallet'): await m.bot.send_message(admin,summary,reply_markup=admin_order(oid))

@router.message(Flow.topup, lambda m: not (m.text or "").startswith('/'))
async def topup_amount(m,state,db):
    try: amount=int(float(m.text.replace(",","")))
    except (ValueError,TypeError): return await m.answer("مبلغ معتبر را به ریال وارد کنید.")
    if amount<=0 or amount>100000000000: return await m.answer("مبلغ باید مثبت و حداکثر ۱۰۰ میلیارد ریال باشد.")
    await state.update_data(amount=amount); await state.set_state(Flow.topup_receipt); await m.answer("رسید را ارسال کنید یا توضیح بنویسید.")

@router.message(Flow.topup_receipt, lambda m: not (m.text or "").startswith("/"))
async def topup_receipt(m,state,db,config):
    data=await state.get_data(); info=m.caption or m.text or "رسید پیوست"
    oid=await db.create_order(m.from_user.id,'topup','wallet',1,data['amount'],data['amount'],'manual',info)
    u=await db.fetchone('SELECT full_name,username,phone,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    await m.answer(f'✅ درخواست شارژ #{oid} ثبت شد و برای بررسی مدیریت ارسال شد.'); await state.clear()
    handle='@'+u['username'] if u and u['username'] else 'ندارد'
    summary=(f'💳 درخواست شارژ ریالی #{oid}\n\n👤 نام: {u["full_name"] if u else m.from_user.full_name}\n'
             f'🆔 شناسه عددی کاربر: {m.from_user.id}\n🔗 یوزرنیم: {handle}\n📱 تلفن تأییدشده: {u["phone"] if u and u["phone"] else "ندارد"}\n'
             f'🛡 سطح احراز: {u["kyc_level"] if u else 0}\n💰 مبلغ: {data["amount"]:,.0f} ریال\n'
             f'📝 توضیح رسید: {info}\n🕓 زمان: {now()}')
    for admin in await recipients(db,config,'wallet'):
        await m.bot.send_message(admin,summary,reply_markup=admin_order(oid))
        if m.photo or m.document:
            try: await m.copy_to(admin,caption=f'📎 رسید شارژ #{oid} | شناسه کاربر: {m.from_user.id}')
            except Exception: import logging; logging.getLogger(__name__).exception('ارسال رسید شارژ به ادمین ناموفق بود')

@router.callback_query(F.data=='withdraw:menu')
async def withdraw_menu(c):
    kb=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='برداشت ریالی به کارت',callback_data='withdraw:fiat')],
        [InlineKeyboardButton(text='برداشت TON به آدرس کیف پول',callback_data='withdraw:ton')]
    ])
    await c.message.answer('روش برداشت را انتخاب کن؛ همه درخواست‌ها دستی بررسی می‌شوند:',reply_markup=kb); await c.answer()

@router.callback_query(F.data.in_({'withdraw:start','withdraw:fiat'}))
async def withdraw_start(c,state,db):
    u=await db.fetchone('SELECT kyc_level,balance FROM users WHERE id=?',(c.from_user.id,))
    if not u or u['kyc_level']<2: return await c.answer('برداشت فقط پس از تأیید سطح ۲ فعال می‌شود.',show_alert=True)
    await state.set_state(Flow.withdraw_amount)
    await c.message.answer(f"مبلغ برداشت به ریال را بفرست. موجودی: {u['balance']:,.0f} ریال؛ درخواست‌ها دستی بررسی و پرداخت می‌شوند.")
    await c.answer()

@router.callback_query(F.data=='withdraw:ton')
async def withdraw_ton_start(c,state,db):
    u=await db.fetchone('SELECT ton_balance,kyc_level FROM users WHERE id=?',(c.from_user.id,))
    if not u or u['kyc_level']<2: return await c.answer('برداشت TON فقط برای سطح ۲ فعال است.',show_alert=True)
    await state.set_state(Flow.withdraw_ton_amount)
    await c.message.answer(f"مقدار TON برای برداشت را بفرست. موجودی قابل برداشت: {u['ton_balance']:,.6f} TON؛ انتقال را مدیریت دستی انجام می‌دهد.")
    await c.answer()

@router.message(Flow.withdraw_ton_amount,lambda m:not (m.text or '').startswith('/'))
async def withdraw_ton_amount(m,state,db):
    try: amount=float((m.text or '').replace(',','').strip())
    except ValueError: return await m.answer('مقدار TON را به‌صورت عددی بفرست.')
    u=await db.fetchone('SELECT ton_balance,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    if not u or u['kyc_level']<2: await state.clear(); return await m.answer('برداشت TON فقط برای سطح ۲ فعال است.')
    if amount<=0 or amount>u['ton_balance']: return await m.answer('مقدار باید مثبت و حداکثر برابر موجودی TON باشد.')
    await state.update_data(withdraw_ton_amount=amount); await state.set_state(Flow.withdraw_ton_address)
    await m.answer('آدرس عمومی کیف پول TON مقصد را بفرست. شبکه و آدرس را دقیق بررسی کن؛ انتقال بلاکچینی پس از پرداخت برگشت‌پذیر نیست.')

@router.message(Flow.withdraw_ton_address,lambda m:not (m.text or '').startswith('/'))
async def withdraw_ton_address(m,state,db,config):
    address=(m.text or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9:_-]{30,100}',address): return await m.answer('آدرس TON معتبر به نظر نمی‌رسد؛ آدرس کامل کیف پول را بدون فاصله بفرست.')
    data=await state.get_data(); amount=float(data['withdraw_ton_amount'])
    result=await db.request_ton_withdrawal(m.from_user.id,amount,address)
    await state.clear()
    if result=='kyc': return await m.answer('برداشت TON فقط برای سطح ۲ فعال است.')
    if result=='balance': return await m.answer('موجودی TON کافی نیست؛ درخواست ثبت نشد.')
    oid=result; await m.answer(f'درخواست برداشت TON #{oid} ثبت شد. مقدار تا بررسی مدیریت رزرو است؛ انتقال خودکار انجام نمی‌شود.')
    u=await db.fetchone('SELECT username,full_name FROM users WHERE id=?',(m.from_user.id,)); username='@'+u['username'] if u and u['username'] else 'ندارد'
    summary=(f'💎 درخواست برداشت TON #{oid}\nکاربر: {u["full_name"] if u else m.from_user.full_name}\n'
             f'شناسه: {m.from_user.id} | یوزرنیم: {username}\nمقدار: {amount:g} TON\nآدرس مقصد: {address}\n'
             'پس از انتقال دستی، دکمه تأیید را بزنید؛ در رد درخواست TON رزروشده آزاد می‌شود.')
    for admin in await recipients(db,config,'wallet'): await m.bot.send_message(admin,summary,reply_markup=admin_order(oid))

@router.message(Flow.withdraw_amount,lambda m:not (m.text or '').startswith('/'))
async def withdraw_amount(m,state,db):
    try: amount=int(m.text.replace(',','').replace('٬','').strip())
    except (ValueError,AttributeError): return await m.answer('مبلغ را به‌صورت عدد صحیح ریال بفرست.')
    u=await db.fetchone('SELECT balance,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    if not u or u['kyc_level']<2: await state.clear(); return await m.answer('برداشت فقط برای احراز سطح ۲ است.')
    if amount<100000 or amount>u['balance']: return await m.answer('مبلغ باید حداقل ۱۰۰٬۰۰۰ ریال و حداکثر برابر موجودی باشد.')
    await state.update_data(withdraw_amount=amount); await state.set_state(Flow.withdraw_sheba)
    await m.answer('شماره کارت بانکی ۱۶رقمی مقصد را بفرست (فقط عدد). مبلغ تا بررسی ادمین رزرو می‌شود؛ واریز را مدیریت دستی انجام می‌دهد.')

@router.message(Flow.withdraw_sheba,lambda m:not (m.text or '').startswith('/'))
async def withdraw_sheba(m,state,db,config):
    card_number=re.sub(r'\D','',m.text or '')
    if not re.fullmatch(r'\d{16}',card_number): return await m.answer('شماره کارت باید دقیقاً ۱۶ رقم باشد.')
    data=await state.get_data(); amount=int(data['withdraw_amount'])
    result=await db.request_withdrawal(m.from_user.id,amount,card_number)
    await state.clear()
    if result=='kyc': return await m.answer('برداشت فقط پس از تأیید سطح ۲ فعال می‌شود.')
    if result=='balance': return await m.answer('موجودی کافی نیست؛ درخواست ثبت نشد.')
    oid=result
    u=await db.fetchone('SELECT full_name,username,phone,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    await m.answer(f'✅ درخواست برداشت #{oid} ثبت شد. مبلغ تا تصمیم ادمین رزرو است؛ پرداخت بانکی فقط به‌صورت دستی انجام می‌شود.')
    handle='@'+u['username'] if u and u['username'] else 'ندارد'
    summary=(f'🏦 درخواست برداشت #{oid}\n\n👤 نام: {u["full_name"] if u else m.from_user.full_name}\n'
             f'🆔 شناسه عددی کاربر: {m.from_user.id}\n🔗 یوزرنیم: {handle}\n📱 تلفن تأییدشده: {u["phone"] if u and u["phone"] else "ندارد"}\n'
             f'🛡 سطح احراز: {u["kyc_level"] if u else 0}\n💰 مبلغ: {amount:,.0f} ریال\n💳 شماره کارت: {card_number}\n'
             f'⚠️ پرداخت خودکار نیست؛ ابتدا اطلاعات را بررسی و سپس انتقال بانکی را دستی انجام دهید.\n🕓 زمان: {now()}')
    for admin_id in await recipients(db,config,'wallet'):
        await m.bot.send_message(admin_id,summary,reply_markup=admin_order(oid))
