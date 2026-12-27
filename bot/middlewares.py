from aiogram import BaseMiddleware
from aiogram.types import TelegramObject,Message,CallbackQuery
from aiogram.filters import CommandStart
from bot.keyboards.common import menu
from bot.handlers.kyc import contact_keyboard

class BlockedUserMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: dict):
        user=getattr(event,'from_user',None); db=data.get('db')
        if user and db:
            row=await db.fetchone('SELECT blocked FROM users WHERE id=?',(user.id,))
            if row and row['blocked']:
                answer=getattr(event,'answer',None)
                if answer:
                    try: await answer('دسترسی حساب شما مسدود شده است.')
                    except Exception: pass
                return None
        return await handler(event,data)

class KycGateMiddleware(BaseMiddleware):
    """Require rules acceptance and Iranian self-contact verification before user actions."""
    async def __call__(self,handler,event:TelegramObject,data:dict):
        user=getattr(event,'from_user',None); db=data.get('db'); config=data.get('config')
        if not user or not db or (config and user.id in config.admin_ids): return await handler(event,data)
        row=await db.fetchone('SELECT rules_accepted,phone FROM users WHERE id=?',(user.id,))
        state=data.get('state')
        current=await state.get_state() if state else None
        if isinstance(event,Message):
            if event.text and (event.text.startswith('/start') or event.text.startswith('/cancel')): return await handler(event,data)
            if not row:
                await event.answer('برای شروع /start را بزنید.'); return None
            if not row['rules_accepted']:
                await event.answer('برای ادامه، ابتدا /start را بزنید و قوانین را بپذیرید.'); return None
            if not row['phone']:
                if event.contact: return await handler(event,data)
                await event.answer('برای استفاده از خدمات، شماره تماس ایرانی خود را با دکمه‌ی اشتراک‌گذاری بفرستید.',reply_markup=contact_keyboard()); return None
            if current== 'Flow:kyc_photo': return await handler(event,data)
            return await handler(event,data)
        if isinstance(event,CallbackQuery):
            if event.data=='kyc:accept': return await handler(event,data)
            if not row or not row['rules_accepted']:
                await event.answer('ابتدا قوانین را با /start بپذیرید.',show_alert=True); return None
            if not row['phone'] and event.data!='kyc:level2':
                await event.answer('ابتدا شماره تماس ایرانی را تأیید کنید.',show_alert=True); return None
            return await handler(event,data)
        return await handler(event,data)
