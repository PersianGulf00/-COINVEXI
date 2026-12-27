from aiogram import BaseMiddleware
from aiogram.types import TelegramObject,Message,CallbackQuery,InlineKeyboardMarkup
from aiogram.client.session.middlewares.base import BaseRequestMiddleware
from aiogram.exceptions import TelegramBadRequest
import logging,json
from bot.keyboards.common import menu
from bot.handlers.kyc import contact_keyboard,kyc2_button
from bot.filters.menu import DEFAULTS

log=logging.getLogger(__name__)

class BlockedUserMiddleware(BaseMiddleware):
    async def __call__(self,handler,event:TelegramObject,data:dict):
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
        staff=await db.fetchone('SELECT permissions FROM staff_admins WHERE user_id=?',(user.id,))
        try: staff_permissions=set(json.loads(staff['permissions'] or '[]')) if staff else set()
        except (ValueError,TypeError): staff_permissions=set()
        state=data.get('state'); current=await state.get_state() if state else None
        admin_message=bool(isinstance(event,Message) and event.text and event.text.split(maxsplit=1)[0].split('@')[0] in ('/admin','/reply','/close','/balance','/user','/block','/unblock','/price','/rates','/toggle','/setdesc','/buttonemoji','/setting','/broadcast'))
        admin_callback=bool(isinstance(event,CallbackQuery) and (event.data.startswith('ap:') or event.data.startswith('decide:') or event.data.startswith(('kyc:approve:','kyc:reject:'))))
        if staff_permissions and (admin_message or admin_callback or (current and current.startswith('Flow:admin_')) or current=='Flow:kyc_reject_reason'):
            return await handler(event,data)
        row=await db.fetchone('SELECT rules_accepted,phone FROM users WHERE id=?',(user.id,))
        if isinstance(event,Message):
            if event.text and event.text.startswith('/start'): return await handler(event,data)
            if event.text and event.text.startswith('/cancel'): return await handler(event,data)
            if not row:
                await event.answer('برای شروع /start را بزنید.'); return None
            if not row['rules_accepted']:
                await event.answer('برای ادامه، ابتدا /start را بزنید و قوانین را بپذیرید.'); return None
            if not row['phone']:
                if event.contact: return await handler(event,data)
                await event.answer('برای استفاده از خدمات، شماره تماس ایرانی خود را با دکمه‌ی اشتراک‌گذاری بفرستید.',reply_markup=contact_keyboard()); return None
            user_level=await db.fetchone('SELECT kyc_level FROM users WHERE id=?',(user.id,))
            if user_level and int(user_level['kyc_level'] or 0)<2:
                state=data.get('state'); current=await state.get_state() if state else None
                if current and any(part in current for part in ('topup','topup_receipt','kyc_photo','kyc_cardholder','kyc_last4')):
                    return await handler(event,data)
                if event.text and event.text.startswith(('/rules','/help')):
                    return await handler(event,data)
                for menu_key in ('wallet','account'):
                    saved=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{menu_key}_label',))
                    label=saved['value'] if saved and saved['value'] else DEFAULTS[menu_key]
                    if event.text==label: return await handler(event,data)
                await event.answer('این بخش پس از احراز سطح ۲ فعال می‌شود. برای شروع درخواست احراز، دکمه‌ی زیر را بزن:',reply_markup=kyc2_button())
                return None
            return await handler(event,data)
        if isinstance(event,CallbackQuery):
            if event.data=='kyc:accept': return await handler(event,data)
            if not row or not row['rules_accepted']:
                await event.answer('ابتدا قوانین را با /start بپذیرید.',show_alert=True); return None
            if not row['phone'] and event.data!='kyc:level2':
                await event.answer('ابتدا شماره تماس ایرانی را تأیید کنید.',show_alert=True); return None
            user_level=await db.fetchone('SELECT kyc_level FROM users WHERE id=?',(user.id,))
            if user_level and int(user_level['kyc_level'] or 0)<2 and event.data not in ('topup','kyc:level2') and not event.data.startswith('topup:'):
                if event.message:
                    await event.message.answer('این بخش پس از احراز سطح ۲ فعال می‌شود. برای شروع درخواست احراز، دکمه‌ی زیر را بزن:',reply_markup=kyc2_button())
                await event.answer('احراز سطح ۲ لازم است.',show_alert=True)
                return None
            return await handler(event,data)
        return await handler(event,data)

class InlineButtonThemeMiddleware(BaseRequestMiddleware):
    """Apply owner-selected visual style and optional custom-emoji icon to every inline keyboard."""
    def __init__(self,db): self.db=db
    async def __call__(self,make_request,bot,method):
        markup=getattr(method,'reply_markup',None)
        if not isinstance(markup,InlineKeyboardMarkup): return await make_request(bot,method)
        settings={row['key']:row['value'] for row in await self.db.fetchall("SELECT key,value FROM settings WHERE key LIKE 'inline_style_%' OR key IN ('inline_button_style','inline_button_emoji_id')")}
        default_style=settings.get('inline_button_style','default')
        emoji=settings.get('inline_button_emoji_id')
        def button_style(button):
            data=button.callback_data or ''
            if data=='kyc:accept': group='rules'
            elif data.startswith(('buy:','premium','orderpay:')): group='products'
            elif data.startswith(('topup','withdraw:','history')): group='payments'
            elif data.startswith(('decide:','kyc:approve:','kyc:reject:')): group='reviews'
            elif data.startswith(('ticket:',)): group='support'
            elif data.startswith('ap:'): group='admin'
            else: group='other'
            return settings.get(f'inline_style_{group}','inherit')
        buttons=[button for row in markup.inline_keyboard for button in row]
        for button in buttons:
            override=button_style(button)
            style=default_style if override=='inherit' else override
            button.style=None if style=='default' else style
            button.icon_custom_emoji_id=emoji or None
        try:
            return await make_request(bot,method)
        except TelegramBadRequest:
            if not emoji: raise
            log.warning('Telegram rejected global custom emoji icon; retrying inline keyboard without icons')
            for button in buttons: button.icon_custom_emoji_id=None
            return await make_request(bot,method)
