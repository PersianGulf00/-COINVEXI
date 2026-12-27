from aiogram import Router,F
from aiogram.types import CallbackQuery
from bot.keyboards.common import ticket
from bot.states import Flow
from bot.database.db import now
from bot.services.emoji import send_text
from bot.filters.menu import MenuButton
from bot.services.admin_access import recipients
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
async def new(c,state): await state.set_state(Flow.ticket); await c.message.answer("پیام یا فایل خود را ارسال کنید."); await c.answer()
@router.message(Flow.ticket, lambda m: not (m.text or "").startswith("/"))
async def create(m,state,db,config):
    cur=await db.execute("INSERT INTO tickets(user_id,created_at,updated_at) VALUES(?,?,?)",(m.from_user.id,now(),now())); tid=cur.lastrowid
    body=m.text or m.caption or "پیوست"; file_id=None; ft=None
    if m.photo: file_id=m.photo[-1].file_id; ft="photo"
    elif m.document: file_id=m.document.file_id; ft="document"
    await db.execute("INSERT INTO ticket_messages(ticket_id,sender_id,body,file_id,file_type,created_at) VALUES(?,?,?,?,?,?)",(tid,m.from_user.id,body,file_id,ft,now()))
    await m.answer(f"تیکت #{tid} ثبت شد."); await state.clear()
    for a in await recipients(db,config,'tickets'):
        await m.bot.send_message(a,f"تیکت #{tid} از کاربر {m.from_user.id}: {body}\nبرای پاسخ: /reply {tid} متن")
        if file_id:
            if ft=="photo": await m.bot.send_photo(a,file_id,caption=f"تیکت #{tid}")
            else: await m.bot.send_document(a,file_id,caption=f"تیکت #{tid}")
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
