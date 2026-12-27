from aiogram.types import ReplyKeyboardMarkup,KeyboardButton,InlineKeyboardMarkup,InlineKeyboardButton
from bot.filters.menu import DEFAULTS,DEFAULT_COLORS
from bot.services.menu_layout import get_layout

async def menu(db,include_custom_emoji=True,kyc_level=2):
    rows=[]
    for group in await get_layout(db):
        row=[]
        for key in group:
            visible=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{key}_visible',))
            if visible and visible['value']=='0': continue
            item=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{key}_label',))
            color=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{key}_color',))
            emoji=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{key}_emoji',)) if include_custom_emoji else None
            style=(color['value'] if color else DEFAULT_COLORS.get(key))
            if style=='default': style=None
            row.append(KeyboardButton(text=item['value'] if item and item['value'] else DEFAULTS[key],style=style,icon_custom_emoji_id=emoji['value'] if emoji else None))
        if row: rows.append(row)
    return ReplyKeyboardMarkup(keyboard=rows,resize_keyboard=True,is_persistent=True)
def products(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⭐ استارز",callback_data="buy:STARS"),InlineKeyboardButton(text="💎 پرمیوم",callback_data="premium")],[InlineKeyboardButton(text="🪙 خرید TON",callback_data="buy:TON"),InlineKeyboardButton(text="🪙 خرید TRX",callback_data="buy:TRX")]])
def admin_order(oid): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ تایید",callback_data=f"decide:yes:{oid}"),InlineKeyboardButton(text="❌ رد",callback_data=f"decide:no:{oid}")]])
def premium(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=x,callback_data=f"buy:PREMIUM_{m}M") for x,m in (("۳ ماهه",3),("۶ ماهه",6),("۱۲ ماهه",12))]])
def wallet(kyc_level=0):
    rows=[[InlineKeyboardButton(text="➕ شارژ ریالی",callback_data="topup:fiat"),InlineKeyboardButton(text="💎 واریز TON",callback_data="topup:ton")]]
    if int(kyc_level or 0)>=2:
        rows.append([InlineKeyboardButton(text="🏦 برداشت ریالی",callback_data="withdraw:fiat"),InlineKeyboardButton(text="💎 برداشت TON",callback_data="withdraw:ton")])
        rows.append([InlineKeyboardButton(text="📑 تاریخچه",callback_data="history")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
def ticket(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تیکت جدید",callback_data="ticket:new"),InlineKeyboardButton(text="تیکت‌های من",callback_data="ticket:list")]])
