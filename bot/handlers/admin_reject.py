import aiosqlite, logging
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from bot.database.db import now
from bot.states import Flow
log=logging.getLogger(__name__)
router=Router()
@router.message(Command('cancel'), Flow.admin_reject)
async def cancel(m,state): await state.clear(); await m.answer('رد سفارش لغو شد؛ از دکمه‌ها دوباره اقدام کنید.')
@router.message(Flow.admin_reject, lambda m: not (m.text or "").startswith("/"))
async def reject_reason(m,state,db,config):
    if m.from_user.id not in config.admin_ids: return
    reason=(m.text or m.caption or '').strip()
    if not reason: return await m.answer('لطفاً دلیل را به‌صورت متن ارسال کنید.')
    data=await state.get_data(); oid=int(data['order_id'])
    row=await db.fetchone('SELECT * FROM orders WHERE id=? AND status=\'pending\'',(oid,))
    if not row:
        await state.clear(); return await m.answer('سفارش دیگر در انتظار بررسی نیست.')
    if row['kind']=='topup': result=await db.decide_topup(oid,m.from_user.id,False,reason)
    elif row['kind']=='purchase': result=await db.settle_wallet_order(oid,m.from_user.id,False,reason)
    elif row['kind']=='withdrawal': result=await db.review_withdrawal(oid,m.from_user.id,False,reason)
    elif row['kind'] in ('crypto_deposit','crypto_withdrawal'): result=await db.review_crypto_order(oid,m.from_user.id,False,reason)
    elif row['kind']=='sell':
        async with aiosqlite.connect(db.path) as conn:
            await conn.execute('BEGIN IMMEDIATE')
            cur=await (await conn.execute('SELECT status FROM orders WHERE id=?',(oid,))).fetchone()
            if not cur or cur[0]!='pending': await conn.rollback(); result=None
            else:
                await conn.execute('UPDATE orders SET status=\'rejected\',admin_id=?,reject_reason=?,updated_at=? WHERE id=?',(m.from_user.id,reason,now(),oid)); await conn.commit(); result=row
    else: result=None
    await state.clear()
    if not result: return await m.answer('رد سفارش انجام نشد؛ احتمالاً قبلاً بررسی شده است.')
    refund=' مبلغ رزروشده به کیف پولت برگشت.' if row['kind']=='withdrawal' else (' مقدار TON رزروشده به موجودی برگشت.' if row['kind']=='crypto_withdrawal' else '')
    try: await m.bot.send_message(row['user_id'],f'درخواست #{oid} رد شد.{refund} دلیل: {reason}')
    except Exception: log.exception('ارسال اعلان رد سفارش ناموفق بود')
    await m.answer(f'سفارش #{oid} با دلیل ثبت‌شده رد شد.')
