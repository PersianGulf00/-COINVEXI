from aiogram import Router,F
from aiogram.types import CallbackQuery
from bot.keyboards.common import wallet
from bot.states import Flow
from bot.filters.menu import MenuButton
router=Router()
@router.message(MenuButton("wallet"))
async def show(m,db):
    u=await db.fetchone("SELECT balance FROM users WHERE id=?",(m.from_user.id,)); await m.answer(f"موجودی: {u['balance']:,.0f} ریال",reply_markup=wallet())
@router.callback_query(F.data=="history")
async def history(c,db):
    rows=await db.fetchall("SELECT kind,amount,balance_after,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 15",(c.from_user.id,))
    await c.message.answer("\n".join(f"{x['created_at']} | {x['kind']} | {x['amount']:+,.0f} ریال | مانده {x['balance_after']:,.0f} ریال" for x in rows) or "تراکنشی ثبت نشده است."); await c.answer()
@router.callback_query(F.data=="topup")
async def topup_start(c,state,db):
    await state.set_state(Flow.topup)
    info=await db.fetchone("SELECT value FROM settings WHERE key='payment_info'")
    extra=f"\nاطلاعات پرداخت: {info['value']}" if info else ""
    await c.message.answer("مبلغ شارژ را به ریال وارد کنید (عدد صحیح)."+extra); await c.answer()
@router.message(Flow.topup, lambda m: not (m.text or "").startswith("/"))
async def topup_amount(m,state,db,config):
    try: amount=int(float(m.text.replace(",","")))
    except (ValueError,TypeError): return await m.answer("مبلغ معتبر را به ریال وارد کنید.")
    if amount<=0 or amount>100000000000: return await m.answer("مبلغ باید مثبت و حداکثر ۱۰۰ میلیارد ریال باشد.")
    await state.update_data(amount=amount); await state.set_state(Flow.topup_receipt); await m.answer("رسید را ارسال کنید یا توضیح بنویسید.")
@router.message(Flow.topup_receipt, lambda m: not (m.text or "").startswith("/"))
async def topup_receipt(m,state,db,config):
    data=await state.get_data(); info=m.caption or m.text or "رسید پیوست"
    oid=await db.create_order(m.from_user.id,"topup","wallet",1,data["amount"],data["amount"],"manual",info)
    await m.answer(f"درخواست شارژ #{oid} ثبت شد و در انتظار بررسی است."); await state.clear()
    for admin in config.admin_ids:
        await m.bot.send_message(admin,f"درخواست شارژ #{oid}\nکاربر: {m.from_user.id}\nمبلغ: {data['amount']:,.0f} ریال\n{info}",reply_markup=__import__('bot.keyboards.common',fromlist=['admin_order']).admin_order(oid))
        if m.photo or m.document:
            try: await m.copy_to(admin)
            except Exception: import logging; logging.getLogger(__name__).exception("ارسال رسید شارژ به ادمین ناموفق بود")
