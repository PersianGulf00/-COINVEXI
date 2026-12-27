import re
from aiogram import Router,F
from bot.keyboards.common import wallet,admin_order
from bot.states import Flow
from bot.database.db import now
from bot.filters.menu import MenuButton
router=Router()

@router.message(MenuButton("wallet"))
async def show(m,db):
    u=await db.fetchone("SELECT balance,kyc_level FROM users WHERE id=?",(m.from_user.id,))
    await m.answer(f"موجودی: {u['balance']:,.0f} ریال\nسطح احراز: {u['kyc_level']}",reply_markup=wallet(u['kyc_level']))

@router.callback_query(F.data=="history")
async def history(c,db):
    rows=await db.fetchall("SELECT kind,amount,balance_after,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 15",(c.from_user.id,))
    await c.message.answer("\n".join(f"{x['created_at']} | {x['kind']} | {x['amount']:+,.0f} ریال | مانده {x['balance_after']:,.0f} ریال" for x in rows) or "تراکنشی ثبت نشده است."); await c.answer()

@router.callback_query(F.data=="topup")
async def topup_start(c,state,db):
    user=await db.fetchone('SELECT kyc_level FROM users WHERE id=?',(c.from_user.id,))
    if not user or user['kyc_level']<1: return await c.answer('ابتدا احراز سطح ۱ را کامل کنید.',show_alert=True)
    card=await db.fetchone('SELECT card_number,holder_name FROM payment_cards WHERE active=1 ORDER BY id DESC LIMIT 1')
    if not card: return await c.answer('کارت پرداخت هنوز در پنل وب ثبت و فعال نشده است.',show_alert=True)
    await state.set_state(Flow.topup)
    await c.message.answer(f"کارت شارژ ریالی:\nشماره کارت: {card['card_number']}\nبه نام: {card['holder_name']}\n\nمبلغ شارژ را به ریال وارد کن (عدد صحیح).")
    await c.answer()

@router.message(Flow.topup, lambda m: not (m.text or "").startswith("/"))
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
    for admin in config.admin_ids:
        await m.bot.send_message(admin,summary,reply_markup=admin_order(oid))
        if m.photo or m.document:
            try: await m.copy_to(admin,caption=f'📎 رسید شارژ #{oid} | شناسه کاربر: {m.from_user.id}')
            except Exception: import logging; logging.getLogger(__name__).exception('ارسال رسید شارژ به ادمین ناموفق بود')

@router.callback_query(F.data=='withdraw:start')
async def withdraw_start(c,state,db):
    u=await db.fetchone('SELECT kyc_level,balance FROM users WHERE id=?',(c.from_user.id,))
    if not u or u['kyc_level']<2: return await c.answer('برداشت فقط پس از تأیید سطح ۲ فعال می‌شود.',show_alert=True)
    await state.set_state(Flow.withdraw_amount)
    await c.message.answer(f"مبلغ برداشت به ریال را بفرست. موجودی: {u['balance']:,.0f} ریال؛ درخواست‌ها دستی بررسی و پرداخت می‌شوند.")
    await c.answer()

@router.message(Flow.withdraw_amount,lambda m:not (m.text or '').startswith('/'))
async def withdraw_amount(m,state,db):
    try: amount=int(m.text.replace(',','').replace('٬','').strip())
    except (ValueError,AttributeError): return await m.answer('مبلغ را به‌صورت عدد صحیح ریال بفرست.')
    u=await db.fetchone('SELECT balance,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    if not u or u['kyc_level']<2: await state.clear(); return await m.answer('برداشت فقط برای احراز سطح ۲ است.')
    if amount<100000 or amount>u['balance']: return await m.answer('مبلغ باید حداقل ۱۰۰٬۰۰۰ ریال و حداکثر برابر موجودی باشد.')
    await state.update_data(withdraw_amount=amount); await state.set_state(Flow.withdraw_sheba)
    await m.answer('شماره شبای ایرانی مقصد را بفرست (IR و ۲۴ رقم). مبلغ تا بررسی ادمین رزرو می‌شود؛ واریز خودکار انجام نمی‌شود.')

@router.message(Flow.withdraw_sheba,lambda m:not (m.text or '').startswith('/'))
async def withdraw_sheba(m,state,db,config):
    sheba=re.sub(r'\s+','',(m.text or '').upper())
    if not re.fullmatch(r'IR\d{24}',sheba): return await m.answer('شبا باید با IR شروع شود و پس از آن دقیقاً ۲۴ رقم داشته باشد.')
    data=await state.get_data(); amount=int(data['withdraw_amount'])
    result=await db.request_withdrawal(m.from_user.id,amount,sheba)
    await state.clear()
    if result=='kyc': return await m.answer('برداشت فقط پس از تأیید سطح ۲ فعال می‌شود.')
    if result=='balance': return await m.answer('موجودی کافی نیست؛ درخواست ثبت نشد.')
    oid=result
    u=await db.fetchone('SELECT full_name,username,phone,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    await m.answer(f'✅ درخواست برداشت #{oid} ثبت شد. مبلغ تا تصمیم ادمین رزرو است؛ پرداخت بانکی فقط به‌صورت دستی انجام می‌شود.')
    handle='@'+u['username'] if u and u['username'] else 'ندارد'
    summary=(f'🏦 درخواست برداشت #{oid}\n\n👤 نام: {u["full_name"] if u else m.from_user.full_name}\n'
             f'🆔 شناسه عددی کاربر: {m.from_user.id}\n🔗 یوزرنیم: {handle}\n📱 تلفن تأییدشده: {u["phone"] if u and u["phone"] else "ندارد"}\n'
             f'🛡 سطح احراز: {u["kyc_level"] if u else 0}\n💰 مبلغ: {amount:,.0f} ریال\n🏧 شماره شبا: {sheba}\n'
             f'⚠️ پرداخت خودکار نیست؛ ابتدا اطلاعات را بررسی و سپس انتقال بانکی را دستی انجام دهید.\n🕓 زمان: {now()}')
    for admin_id in config.admin_ids:
        await m.bot.send_message(admin_id,summary,reply_markup=admin_order(oid))
