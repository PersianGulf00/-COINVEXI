import aiosqlite, logging
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from bot.database.db import now
from bot.states import Flow
from bot.services.admin_access import is_allowed
from bot.services.kyc_queue import refresh_queue_message
log=logging.getLogger(__name__)
router=Router()
@router.message(Command('cancel'), Flow.admin_reject)
async def cancel(m,state): await state.clear(); await m.answer('رد سفارش لغو شد؛ از دکمه‌ها دوباره اقدام کنید.')

@router.message(Command('cancel'),Flow.kyc_reject_reason)
async def cancel_kyc_reject(m,state):
    data=await state.get_data(); keep={k:data[k] for k in ('kyc_list_message_id','kyc_list_chat_id') if k in data}
    await state.clear()
    if keep: await state.update_data(**keep)
    await m.answer('رد درخواست احراز لغو شد؛ درخواست همچنان در انتظار بررسی است.')

@router.message(Flow.kyc_reject_reason,lambda m:not (m.text or '').startswith('/'))
async def kyc_reject_reason(m,state,db,config):
    if not await is_allowed(m.from_user.id,config,db,'kyc'): return
    reason=(m.text or '').strip()
    if not reason: return await m.answer('دلیل رد را به‌صورت متن بنویس.')
    if len(reason)>1000: return await m.answer('دلیل رد حداکثر ۱۰۰۰ نویسه باشد.')
    data=await state.get_data(); request_id=int(data['kyc_request_id'])
    row=await db.review_kyc_request(request_id,m.from_user.id,False,reason)
    if not row:
        await refresh_queue_message(m.bot,db,state); await state.clear()
        return await m.answer('درخواست دیگر در انتظار بررسی نیست.')
    detail_id=data.get('kyc_detail_message_id'); detail_chat=data.get('kyc_detail_chat_id')
    if detail_id and detail_chat:
        try: await m.bot.delete_message(detail_chat,detail_id)
        except Exception: log.exception('حذف پیام بررسی احراز از پنل ناموفق بود')
    await refresh_queue_message(m.bot,db,state)
    await state.clear()
    try: await m.bot.send_message(row['user_id'],f'درخواست احراز سطح ۲ #{request_id} رد شد. دلیل: {reason}')
    except Exception: log.exception('ارسال دلیل رد احراز برای کاربر ناموفق بود')
    await m.answer(f'درخواست احراز #{request_id} رد شد و دلیل برای کاربر ارسال شد.')
@router.message(Flow.admin_reject, lambda m: not (m.text or "").startswith("/"))
async def reject_reason(m,state,db,config):
    reason=(m.text or m.caption or '').strip()
    if not reason: return await m.answer('لطفاً دلیل را به‌صورت متن ارسال کنید.')
    data=await state.get_data(); oid=int(data['order_id'])
    admin_message_id=data.get('admin_message_id'); admin_chat_id=data.get('admin_chat_id')
    row=await db.fetchone('SELECT * FROM orders WHERE id=? AND status=\'pending\'',(oid,))
    if not row:
        await state.clear(); return await m.answer('سفارش دیگر در انتظار بررسی نیست.')
    permission='wallet' if row['kind'] in ('topup','withdrawal','crypto_deposit','crypto_withdrawal') else 'orders'
    if not await is_allowed(m.from_user.id,config,db,permission): return await m.answer('برای رد این نوع درخواست دسترسی ندارید.')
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
    refund=(' مبلغ رزروشده به کیف پولت برگشت.' if row['kind']=='withdrawal' else (' مقدار TON رزروشده به موجودی برگشت.' if row['kind']=='crypto_withdrawal' else (' مبلغ کسرشده از کیف پول به موجودی‌ات برگشت.' if row['kind']=='purchase' and row['payment_method']=='wallet' and row.get('wallet_reserved') else '')))
    try: await m.bot.send_message(row['user_id'],f'درخواست #{oid} رد شد.{refund} دلیل: {reason}')
    except Exception: log.exception('ارسال اعلان رد سفارش ناموفق بود')
    if admin_message_id and admin_chat_id:
        try: await m.bot.delete_message(admin_chat_id,admin_message_id)
        except Exception:
            log.exception('حذف پیام سفارش ردشده ناموفق بود')
            try: await m.bot.edit_message_reply_markup(admin_chat_id,admin_message_id,reply_markup=None)
            except Exception: pass
    await m.answer(f'سفارش #{oid} با دلیل ثبت‌شده رد شد؛ پیام سفارش از چت ادمین حذف شد.')
