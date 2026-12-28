import asyncio
import logging
import aiosqlite
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery
from bot.states import Flow
from bot.database.db import now
from bot.services.admin_access import is_allowed,staff_permissions

log = logging.getLogger(__name__)
router = Router()
async def allowed(uid,config,db,permission='all'): return await is_allowed(uid,config,db,permission)

@router.message(Command("admin"))
async def panel(m, db, config):
    if not await allowed(m.from_user.id,config,db,'home'):
        return await m.answer(f"دسترسی پنل ندارید. شناسه تلگرام شما: {m.from_user.id}")
    from bot.keyboards.admin import admin_home
    permissions=await staff_permissions(db,m.from_user.id); superadmin=m.from_user.id in config.admin_ids
    if superadmin or 'all' in permissions:
        s=await db.fetchone("SELECT (SELECT COUNT(*) FROM users) users,(SELECT COUNT(*) FROM orders WHERE status='pending') pending,(SELECT COUNT(*) FROM tickets WHERE status IN ('open','answered')) tickets")
        text=f"پنل مدیریت COINVEXISHOP\n\nکاربران: {s['users']} | سفارش‌های منتظر: {s['pending']} | تیکت‌های باز: {s['tickets']}\nیک بخش را انتخاب کن:"
    else: text='پنل همکاران؛ بخش مجاز را انتخاب کن:'
    await m.answer(text,reply_markup=admin_home(permissions={'all'} if superadmin else permissions,superadmin=superadmin))

@router.message(Command("user"))
async def find_user(m, db, config):
    if not await allowed(m.from_user.id,config,db,'users'): return
    try: uid=int(m.text.split(maxsplit=1)[1])
    except (ValueError,IndexError): return await m.answer("استفاده: /user <telegram_id>")
    u=await db.fetchone("SELECT * FROM users WHERE id=?",(uid,))
    await m.answer(f"ID: {u['id']}\nنام: {u['full_name']}\nنام کاربری: @{u['username'] or 'ندارد'}\nموجودی: {u['balance']:,.0f} ریال\nموجودی TON: {u['ton_balance']:,.6f} TON\nدارنده کارت احراز: {u['bank_cardholder_name'] or 'ثبت نشده'} | ۴ رقم آخر: {u['bank_card_last4'] or 'ندارد'}\nمسدود: {'بله' if u['blocked'] else 'خیر'}\nثبت: {u['created_at']}" if u else "کاربر پیدا نشد.")

@router.message(Command("balance"))
async def balance(m,db,config):
    if not await allowed(m.from_user.id,config,db,'users'): return
    try: _,uid,delta,*reason=m.text.split(); uid=int(uid); delta=float(delta)
    except (ValueError,IndexError): return await m.answer("/balance <id> <مبلغ مثبت/منفی> <دلیل>")
    ok=await db.change_balance(uid,delta," ".join(reason) or "اصلاح ادمین")
    await m.answer("موجودی و دفترکل بروزرسانی شد." if ok else "کاربر ناموجود یا موجودی منفی می‌شود.")

async def set_block(m, db, config, value):
    if not await allowed(m.from_user.id,config,db,'users'): return
    try: uid=int(m.text.split()[1])
    except (ValueError,IndexError): return await m.answer("شناسه کاربر را وارد کنید.")
    await db.execute("UPDATE users SET blocked=? WHERE id=?",(value,uid)); await m.answer("انجام شد.")
@router.message(Command("block"))
async def block(m,db,config): await set_block(m,db,config,1)
@router.message(Command("unblock"))
async def unblock(m,db,config): await set_block(m,db,config,0)

@router.message(Command("price"))
async def set_price(m,db,config):
    if not await allowed(m.from_user.id,config,db,'catalog'): return
    try: _,symbol,value=m.text.split(); value=float(value)
    except (ValueError,IndexError): return await m.answer("/price <SYMBOL> <قیمت>")
    if value<0: return await m.answer("قیمت منفی مجاز نیست.")
    if value == 0:
        await db.execute("UPDATE prices SET override=NULL WHERE symbol=?",(symbol.upper(),))
        await m.answer("قیمت دستی حذف شد؛ قیمت API/کش استفاده خواهد شد.")
    else:
        await db.update_price(symbol.upper(),override=value)
        await m.answer("قیمت دستی ذخیره شد.")

@router.message(Command("rates"))
async def rates(m,db,config):
    if not await allowed(m.from_user.id,config,db,'catalog'): return
    try: _,symbol,markup,fee=m.text.split(); markup=float(markup); fee=float(fee)
    except (ValueError,IndexError): return await m.answer("/rates <SYMBOL> <markup%> <fee%>")
    if min(markup,fee)<0 or max(markup,fee)>500: return await m.answer("درصد باید بین صفر تا ۵۰۰ باشد.")
    await db.update_price(symbol.upper(),markup=markup,fee=fee); await m.answer("درصد سود و کارمزد تنظیم شد.")

@router.message(Command("toggle"))
async def toggle(m,db,config):
    if not await allowed(m.from_user.id,config,db,'catalog'): return
    try: _,symbol,side,value=m.text.split(); symbol=symbol.upper(); value=int(value.lower() in ('on','1','yes'))
    except ValueError: return await m.answer("/toggle <SYMBOL> <buy|sell> <on|off>")
    except Exception: return await m.answer("/toggle <SYMBOL> <buy|sell> <on|off>")
    if side not in ('buy','sell'): return await m.answer("بخش باید buy یا sell باشد.")
    if not await db.price(symbol): await db.update_price(symbol,price=0)
    col='buy_enabled' if side=='buy' else 'sell_enabled'
    await db.execute(f"UPDATE prices SET {col}=? WHERE symbol=?",(value,symbol)); await m.answer("تنظیم شد.")

@router.message(Command('setdesc'))
async def set_product_description(m,state,config):
    if not await allowed(m.from_user.id,config,db,'catalog'): return
    try: symbol=m.text.split(maxsplit=1)[1].strip().upper()
    except IndexError: return await m.answer('فرمت: /setdesc TON | TRX | STARS | PREMIUM_3M | PREMIUM_6M | PREMIUM_12M')
    valid={'TON','TRX','STARS','PREMIUM_3M','PREMIUM_6M','PREMIUM_12M'}
    if symbol not in valid: return await m.answer('کد محصول نامعتبر است.')
    await state.set_state(Flow.admin_product_description); await state.update_data(description_symbol=symbol)
    await m.answer(f'توضیحات جدید {symbol} را در یک پیام بفرست. هرجا می‌خواهی قیمت زنده قرار بگیرد، عیناً {{{{price}}}} بنویس. Custom Emoji متحرک همان پیام خودکار ذخیره می‌شود؛ حداکثر ۱۵۰۰ نویسه. /cancel لغو می‌کند.')

@router.message(Command('buttonemoji'))
async def set_global_inline_emoji(m,state,db,config):
    if not await allowed(m.from_user.id,config,db,'settings'): return
    await state.set_state(Flow.admin_input); await state.update_data(panel_action='inline_button_emoji')
    await m.answer('یک پیام متنی بفرست که داخلش خود Custom Emoji تلگرام باشد. شناسه‌ی entity خودکار برای آیکن همه‌ی دکمه‌های داخل پیام ذخیره می‌شود؛ ایموجی Unicode عادی کافی نیست.')

@router.message(Command("setting"))
async def setting(m,db,config):
    if not await allowed(m.from_user.id,config,db,'settings'): return
    try: _,key,value=m.text.split(maxsplit=2)
    except ValueError: return await m.answer("/setting <support_username|support_message|welcome|rules|payment_info> <value>")
    await db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,value)); await m.answer("تنظیم ذخیره شد.")

@router.message(Command("reply"))
async def reply(m,db,config):
    if not await allowed(m.from_user.id,config,db,'tickets'): return
    try: _,tid,text=m.text.split(maxsplit=2); tid=int(tid)
    except ValueError: return await m.answer("/reply <ticket_id> <متن پاسخ>")
    t=await db.fetchone("SELECT * FROM tickets WHERE id=?",(tid,))
    if not t: return await m.answer("تیکت پیدا نشد.")
    await db.execute("INSERT INTO ticket_messages(ticket_id,sender_id,body,created_at) VALUES(?,?,?,?)",(tid,m.from_user.id,text,now()))
    await db.execute("UPDATE tickets SET status='answered',updated_at=? WHERE id=?",(now(),tid))
    try: await m.bot.send_message(t['user_id'],f"پاسخ تیکت #{tid}:\n{text}")
    except Exception: log.exception("ارسال پاسخ تیکت ناموفق بود")
    await m.answer("پاسخ ارسال شد.")

@router.message(Command("close"))
async def close(m,db,config):
    if not await allowed(m.from_user.id,config,db,'tickets'): return
    try: tid=int(m.text.split()[1])
    except (ValueError,IndexError): return await m.answer("/close <ticket_id>")
    t=await db.fetchone("SELECT user_id FROM tickets WHERE id=?",(tid,))
    if not t: return await m.answer("تیکت پیدا نشد.")
    await db.execute("UPDATE tickets SET status='closed',updated_at=? WHERE id=?",(now(),tid)); await m.bot.send_message(t['user_id'],f"تیکت #{tid} بسته شد."); await m.answer("تیکت بسته شد.")

@router.message(Command("broadcast"))
async def broadcast(m,db,config):
    if not await allowed(m.from_user.id,config,db,'broadcast'): return
    text=m.text.partition(' ')[2].strip()
    if not text: return await m.answer("/broadcast <متن پیام>")
    users=await db.fetchall("SELECT id FROM users WHERE blocked=0")
    sent=failed=0
    for row in users:
        try: await m.bot.send_message(row['id'],text); sent+=1
        except Exception: failed+=1
        await asyncio.sleep(.04)
    await m.answer(f"ارسال تمام شد. موفق: {sent}، ناموفق: {failed}")

@router.callback_query(F.data.startswith("decide:"))
async def decide(c,db,config,state):
    try: _,action,oid=c.data.split(":"); oid=int(oid)
    except ValueError: return await c.answer("درخواست نامعتبر است",show_alert=True)
    row=await db.fetchone("SELECT * FROM orders WHERE id=?",(oid,))
    if not row or row['status']!='pending': return await c.answer("قبلاً بررسی شده است",show_alert=True)
    permission='wallet' if row['kind'] in ('topup','withdrawal','crypto_deposit','crypto_withdrawal') else 'orders'
    if not await allowed(c.from_user.id,config,db,permission): return await c.answer("دسترسی ندارید",show_alert=True)
    if action == 'no':
        await state.set_state(Flow.admin_reject); await state.update_data(order_id=oid,admin_message_id=c.message.message_id,admin_chat_id=c.message.chat.id)
        await c.message.answer(f"دلیل رد سفارش #{oid} را در یک پیام بفرستید؛ برای لغو /cancel را بزنید.")
        return await c.answer()
    approved=action=='yes'
    if row['kind']=='topup': result=await db.decide_topup(oid,c.from_user.id,approved)
    elif row['kind']=='purchase': result=await db.settle_wallet_order(oid,c.from_user.id,approved)
    elif row['kind']=='withdrawal': result=await db.review_withdrawal(oid,c.from_user.id,approved)
    elif row['kind'] in ('crypto_deposit','crypto_withdrawal'): result=await db.review_crypto_order(oid,c.from_user.id,approved)
    elif row['kind']=='sell':
        async with aiosqlite.connect(db.path) as conn:
            await conn.execute("BEGIN IMMEDIATE")
            cur=await (await conn.execute("SELECT * FROM orders WHERE id=?",(oid,))).fetchone()
            if not cur or cur[7]!='pending': await conn.rollback(); result=None
            else:
                if approved and row['payment_method']=='wallet':
                    u=await (await conn.execute("SELECT balance FROM users WHERE id=?",(row['user_id'],))).fetchone(); bal=u[0]+row['total']
                    await conn.execute("UPDATE users SET balance=? WHERE id=?",(bal,row['user_id']))
                    await conn.execute("INSERT INTO transactions(user_id,kind,amount,balance_after,reference,reason,created_at) VALUES(?,?,?,?,?,?,?)",(row['user_id'],'sell_credit',row['total'],bal,str(oid),'فروش ارز تایید شد',now()))
                await conn.execute("UPDATE orders SET status=?,admin_id=?,updated_at=? WHERE id=?",('approved' if approved else 'rejected',c.from_user.id,now(),oid)); await conn.commit(); result=dict(row)
    else: result=None
    if result == 'insufficient': return await c.answer('موجودی کیف پول کاربر کافی نیست؛ سفارش باز ماند.',show_alert=True)
    if not result: return await c.answer("عملیات انجام نشد",show_alert=True)
    status='تایید شد' if approved else 'رد شد'
    note='؛ پرداخت کارت فقط پس از انتقال دستی ادمین انجام می‌شود.' if approved and row['kind']=='withdrawal' else ('؛ TON پس از تأیید به موجودی اضافه شد.' if approved and row['kind']=='crypto_deposit' else ('؛ برداشت فقط پس از انتقال دستی TON توسط ادمین تأیید شود.' if approved and row['kind']=='crypto_withdrawal' else ("؛ معادل سفارش به کیف پول افزوده شد." if approved and row['kind']=='sell' and row['payment_method']=='wallet' else "")))
    try: await c.bot.send_message(row['user_id'],f"درخواست #{oid} {status}{note}")
    except Exception: log.exception("اعلان وضعیت سفارش ناموفق بود")
    try: await c.message.delete()
    except Exception:
        log.exception('حذف پیام سفارش بررسی‌شده ناموفق بود')
        try: await c.message.edit_reply_markup(reply_markup=None)
        except Exception: pass
    await c.answer(status)
