import logging
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton

log=logging.getLogger(__name__)

async def pending_kyc(db):
    return await db.fetchall("SELECT k.id,k.user_id,k.created_at,k.photo_file_id,u.full_name,u.username,u.phone,u.bank_cardholder_name,u.bank_card_last4 FROM kyc_requests k JOIN users u ON u.id=k.user_id WHERE k.status='pending' ORDER BY k.id DESC LIMIT 30")

def queue_keyboard(rows):
    buttons=[]
    for row in rows:
        username='@'+row['username'] if row.get('username') else 'بدون یوزرنیم'
        label=f"{row['full_name'][:20]} · {username[:20]} · #{row['id']}"
        buttons.append([InlineKeyboardButton(text=label,callback_data=f"ap:kycitem:{row['id']}")])
    if not rows:
        buttons.append([InlineKeyboardButton(text='بازگشت به پنل',callback_data='ap:home')])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

async def refresh_queue_message(bot,db,state):
    data=await state.get_data()
    message_id=data.get('kyc_list_message_id'); chat_id=data.get('kyc_list_chat_id')
    if not message_id or not chat_id: return
    rows=await pending_kyc(db)
    text='درخواست‌های احراز در انتظار بررسی؛ برای مشاهده عکس و جزئیات روی نام کاربر بزن:' if rows else 'درخواست احرازِ در انتظار بررسی وجود ندارد.'
    try:
        await bot.edit_message_text(text,chat_id=chat_id,message_id=message_id,reply_markup=queue_keyboard(rows))
    except Exception:
        log.exception('Could not refresh KYC queue message chat_id=%s message_id=%s',chat_id,message_id)
