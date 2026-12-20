from aiogram import Router,F
from aiogram.types import CallbackQuery
from bot.keyboards.common import premium
from bot.states import Flow
router=Router()
@router.callback_query(F.data=="premium")
async def premium_cb(c): await c.message.answer("مدت اشتراک:",reply_markup=premium()); await c.answer()
@router.callback_query(F.data.startswith("buy:"))
async def choose(c,state,db):
    item=c.data.split(":",1)[1]; p=await db.price(item)
    if not p or not p["buy_enabled"]: await c.answer("فروش این محصول فعلاً غیرفعال است",show_alert=True); return
    await state.update_data(item=item, unit=float(p["override"] if p["override"] is not None else p["price"])*(1+float(p["markup"])/100))
    base=float(p['override'] if p['override'] is not None else p['price'])
    await state.set_state(Flow.quantity); await c.message.answer(f"قیمت هر واحد {item}: {base*(1+float(p['markup'])/100):,.0f} ریال. مقدار را بفرستید."); await c.answer()
@router.message(Flow.quantity, lambda m: not (m.text or "").startswith("/"))
async def quantity(m,state):
    try: q=float(m.text)
    except (ValueError,TypeError): return await m.answer("مقدار عددی ارسال کنید.")
    if not 0<q<=1000000: return await m.answer("مقدار باید بزرگ‌تر از صفر و حداکثر 1,000,000 باشد.")
    d=await state.get_data(); total=round(q*d["unit"]); await state.update_data(quantity=q,total=total); await state.set_state(Flow.details)
    await m.answer(f"جمع تقریبی {total:,.0f} ریال. روش پرداخت را بنویسید: wallet یا manual و سپس توضیح/رسید.")
@router.message(Flow.details, lambda m: not (m.text or "").startswith("/"))
async def details(m,state,db,config):
    d=await state.get_data(); text=m.text or m.caption or "فایل پیوست"; method="wallet" if text.lower().startswith("wallet") else "manual"
    oid=await db.create_order(m.from_user.id,"purchase",d["item"],d["quantity"],d["unit"],d["total"],method,text)
    await m.answer(f"سفارش #{oid} ثبت شد؛ قیمت آن ثابت است و پس از بررسی ادمین انجام می‌شود."); await state.clear()
    from bot.keyboards.common import admin_order
    for admin in config.admin_ids:
        await m.bot.send_message(admin,f"سفارش #{oid}\nکاربر {m.from_user.id} | {d['item']} × {d['quantity']}\nمبلغ {d['total']:,.0f} ریال | پرداخت {method}\n{text}",reply_markup=admin_order(oid))
        if m.photo or m.document:
            try: await m.copy_to(admin)
            except Exception: pass
