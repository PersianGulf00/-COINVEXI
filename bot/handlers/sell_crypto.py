from aiogram import Router,F
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
from bot.states import Flow
from bot.services.pricing import round_to_thousand
from bot.services.admin_access import recipients
router=Router()
@router.callback_query(F.data.startswith("sell:"))
async def choose(c,state,db):
    symbol=c.data.split(":")[1]; p=await db.price(symbol)
    if not p or not p["sell_enabled"]: await c.answer("خرید این ارز موقتاً غیرفعال است",show_alert=True); return
    base=float(p["override"] if p["override"] is not None else p["price"])
    fee=float(p["fee"]); rate=round_to_thousand(base*(1-fee/100))
    if rate<=0: await c.answer("قیمت هنوز در دسترس نیست",show_alert=True); return
    await state.update_data(symbol=symbol,rate=rate); await state.set_state(Flow.sell_quantity)
    await c.message.answer(f"نرخ مرجع بازار: {base:,.0f} ریال/{symbol}\nکارمزد خرید از شما: {fee:g}%\nنرخ نهایی پرداخت: {rate:,.0f} ریال/{symbol}\nمقدار را وارد کنید:"); await c.answer()
@router.message(Flow.sell_quantity, lambda m: not (m.text or "").startswith("/"))
async def amount(m,state):
    try:q=float(m.text)
    except (ValueError,TypeError):return await m.answer("مقدار معتبر نیست.")
    data=await state.get_data()
    if data.get('symbol')=='TON' and q<0.1:return await m.answer('حداقل مقدار فروش تون ۰٫۱ TON است.')
    if q<=0:return await m.answer("مقدار باید مثبت باشد.")
    await state.update_data(quantity=q); await state.set_state(Flow.sell_info); await m.answer("TXID/آدرس و روش تسویه (wallet برای اعتبار کیف پول یا مشخصات تسویه دستی) را ارسال کنید.")
@router.message(Flow.sell_info, lambda m: not (m.text or "").startswith("/"))
async def info(m,state,db,config):
    d=await state.get_data(); text=m.text or m.caption or "فایل پیوست"; method="wallet" if "wallet" in text.lower() else "manual"
    oid=await db.create_order(m.from_user.id,"sell",d["symbol"],d["quantity"],d["rate"],round_to_thousand(d["quantity"]*d["rate"]),method,text)
    await m.answer(f"درخواست فروش #{oid} در صف بررسی دستی است. مبلغ کیف پول تنها پس از تایید ادمین ثبت می‌شود."); await state.clear()
    from bot.keyboards.common import admin_order
    for a in await recipients(db,config,'orders'):
        await m.bot.send_message(a,f"فروش ارز #{oid} کاربر {m.from_user.id}: {d['quantity']} {d['symbol']}، مبلغ {round_to_thousand(d['quantity']*d['rate']):,.0f} ریال\n{text}",reply_markup=admin_order(oid))
        if m.photo or m.document:
            try: await m.copy_to(a)
            except Exception: pass
