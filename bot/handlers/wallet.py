from aiogram import Router,F
from aiogram.types import CallbackQuery
from bot.keyboards.common import wallet
from bot.states import Flow
router=Router()
@router.message(F.text=="👛 کیف پول")
async def show(m,db):
    u=await db.fetchone("SELECT balance FROM users WHERE id=?",(m.from_user.id,)); await m.answer(f"موجودی: {u['balance']:.2f} USDT",reply_markup=wallet())
@router.callback_query(F.data=="history")
async def history(c,db):
    rows=await db.fetchall("SELECT kind,amount,balance_after,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 15",(c.from_user.id,))
    await c.message.answer("\n".join(f"{x['created_at']} | {x['kind']} | {x['amount']:+.2f} | مانده {x['balance_after']:.2f}" for x in rows) or "تراکنشی ثبت نشده است."); await c.answer()
@router.callback_query(F.data=="topup")
async def topup_start(c,state,db):
    await state.set_state(Flow.topup)
    info=await db.fetchone("SELECT value FROM settings WHERE key='payment_info'")
    extra=f"\nاطلاعات پرداخت: {info['value']}" if info else ""
    await c.message.answer("مبلغ شارژ به USDT را ارسال کنید."+extra); await c.answer()
@router.message(Flow.topup)
async def topup_amount(m,state,db,config):
    try: amount=float(m.text.replace(",",""))
    except ValueError: return await m.answer("مبلغ معتبر وارد کنید.")
    if amount<=0 or amount>1000000: return await m.answer("مبلغ باید بین 0 و 1,000,000 باشد.")
    await state.update_data(amount=amount); await state.set_state(Flow.topup_receipt); await m.answer("رسید را ارسال کنید یا توضیح بنویسید.")
@router.message(Flow.topup_receipt)
async def topup_receipt(m,state,db,config):
    data=await state.get_data(); info=m.caption or m.text or "رسید پیوست"
    oid=await db.create_order(m.from_user.id,"topup","wallet",1,data["amount"],data["amount"],"manual",info)
    await m.answer(f"درخواست شارژ #{oid} ثبت شد و در انتظار بررسی است."); await state.clear()
    for admin in config.admin_ids:
        await m.bot.send_message(admin,f"درخواست شارژ #{oid}\nکاربر: {m.from_user.id}\nمبلغ: {data['amount']:.2f}\n{info}",reply_markup=__import__('bot.keyboards.common',fromlist=['admin_order']).admin_order(oid))
        if m.photo or m.document:
            try: await m.copy_to(admin)
            except Exception: import logging; logging.getLogger(__name__).exception("ارسال رسید شارژ به ادمین ناموفق بود")
