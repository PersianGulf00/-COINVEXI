from aiogram import Router,F
from aiogram.types import CallbackQuery,InlineKeyboardMarkup,InlineKeyboardButton
from bot.keyboards.common import ticket
from bot.states import Flow
from bot.database.db import now
from bot.services.emoji import send_text
from bot.filters.menu import MenuButton
from bot.services.admin_access import recipients,is_allowed
router=Router()

@router.message(MenuButton("support"))
async def support(m,db,config):
    custom=await db.fetchone("SELECT value FROM settings WHERE key='support_message'")
    await send_text(m,custom['value'] if custom and custom['value'].strip() else "پشتیبانی",db,'support_message',reply_markup=ticket())
    setting=await db.fetchone("SELECT value FROM settings WHERE key='support_username'")
    handle=setting['value'] if setting else config.support_username
    if handle:
        username=handle.lstrip('@')
        await m.answer(f"ارتباط مستقیم با پشتیبانی: https://t.me/{username}")

@router.callback_query(F.data=="ticket:new")
async def new(c,state):
    await state.set_state(Flow.ticket)
    await c.message.answer("پیام یا فایل خود را ارسال کنید.")
    await c.answer()

@router.message(Flow.ticket,lambda m:not (m.text or '').startswith('/'))
async def create(m,state,db,config):
    cur=await db.execute("INSERT INTO tickets(user_id,created_at,updated_at) VALUES(?,?,?)",(m.from_user.id,now(),now()))
    tid=cur.lastrowid
    body=m.text or m.caption or "پیوست"; file_id=None; ft=None
    if m.photo: file_id=m.photo[-1].file_id; ft='photo'
    elif m.document: file_id=m.document.file_id; ft='document'
    await db.execute("INSERT INTO ticket_messages(ticket_id,sender_id,body,file_id,file_type,created_at) VALUES(?,?,?,?,?,?)",(tid,m.from_user.id,body,file_id,ft,now()))
    await m.answer(f"تیکت #{tid} ثبت شد.")
    await state.clear()
    reply_kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='✉️ پاسخ به تیکت مشتری',callback_data=f'ticket:reply:{tid}')]])
    for admin_id in await recipients(db,config,'tickets'):
        await m.bot.send_message(admin_id,f"🎫 تیکت #{tid} از کاربر {m.from_user.id}:\n{body}",reply_markup=reply_kb)
        if file_id:
            if ft=='photo': await m.bot.send_photo(admin_id,file_id,caption=f"پیوست تیکت #{tid}")
            else: await m.bot.send_document(admin_id,file_id,caption=f"پیوست تیکت #{tid}")

@router.callback_query(F.data.startswith('ticket:reply:'))
async def begin_reply(c,state,db,config):
    if not await is_allowed(c.from_user.id,config,db,'tickets'):
        return await c.answer('دسترسی پاسخ به تیکت ندارید.',show_alert=True)
    try: tid=int(c.data.rsplit(':',1)[1])
    except ValueError: return await c.answer('شناسه تیکت نامعتبر است.',show_alert=True)
    row=await db.fetchone('SELECT id FROM tickets WHERE id=?',(tid,))
    if not row: return await c.answer('تیکت پیدا نشد.',show_alert=True)
    await state.set_state(Flow.admin_reply)
    await state.update_data(reply_ticket_id=tid)
    await c.message.answer(f"پاسخ تیکت #{tid} را به‌صورت متن یا فایل بفرستید. برای لغو /cancel را بزنید.")
    await c.answer()

@router.message(Flow.admin_reply)
async def send_ticket_reply(m,state,db,config):
    if (m.text or '').strip()=='/cancel':
        await state.clear()
        return await m.answer('پاسخ لغو شد.')
    if not await is_allowed(m.from_user.id,config,db,'tickets'):
        await state.clear()
        return await m.answer('دسترسی پاسخ به تیکت ندارید.')
    data=await state.get_data(); tid=data.get('reply_ticket_id')
    row=await db.fetchone('SELECT user_id FROM tickets WHERE id=?',(tid,)) if tid else None
    if not row:
        await state.clear()
        return await m.answer('تیکت پیدا نشد؛ دوباره از اعلان تیکت اقدام کنید.')
    body=m.text or m.caption or ''
    file_id=None; file_type=None
    if m.photo: file_id=m.photo[-1].file_id; file_type='photo'
    elif m.document: file_id=m.document.file_id; file_type='document'
    if not body and not file_id:
        return await m.answer('متن پاسخ یا یک فایل/عکس بفرستید؛ برای لغو /cancel را بزنید.')
    await db.execute('INSERT INTO ticket_messages(ticket_id,sender_id,body,file_id,file_type,created_at) VALUES(?,?,?,?,?,?)',(tid,m.from_user.id,body or 'پیوست پشتیبانی',file_id,file_type,now()))
    await db.execute("UPDATE tickets SET status='answered',updated_at=? WHERE id=?",(now(),tid))
    try:
        if file_type=='photo': await m.bot.send_photo(row['user_id'],file_id,caption=f"پاسخ تیکت #{tid}:\n{body}" if body else f"پاسخ تیکت #{tid}")
        elif file_type=='document': await m.bot.send_document(row['user_id'],file_id,caption=f"پاسخ تیکت #{tid}:\n{body}" if body else f"پاسخ تیکت #{tid}")
        else: await m.bot.send_message(row['user_id'],f"پاسخ تیکت #{tid}:\n{body}")
    except Exception:
        import logging
        logging.getLogger(__name__).exception('ارسال پاسخ تیکت #%s به مشتری ناموفق بود',tid)
        return await m.answer('پاسخ ذخیره شد ولی ارسال به مشتری ناموفق بود؛ ممکن است ربات برای او قابل دسترسی نباشد. تیکت را از فهرست بررسی کنید.')
    await state.clear()
    await m.answer(f'✅ پاسخ تیکت #{tid} برای مشتری ارسال شد.')

@router.callback_query(F.data=="ticket:list")
async def listing(c,db):
    rows=await db.fetchall("SELECT id,status,created_at FROM tickets WHERE user_id=? ORDER BY id DESC LIMIT 20",(c.from_user.id,))
    if not rows:
        await c.message.answer("تیکتی ندارید.")
    else:
        for r in rows:
            msgs=await db.fetchall("SELECT sender_id,body,created_at FROM ticket_messages WHERE ticket_id=? ORDER BY id",(r['id'],))
            history="\n".join(f"{'پشتیبانی' if x['sender_id']!=c.from_user.id else 'شما'}: {x['body'] or 'فایل'}" for x in msgs)
            await c.message.answer(f"تیکت #{r['id']} — {r['status']} — {r['created_at']}\n{history}")
    await c.answer()
