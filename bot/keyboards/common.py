from aiogram.types import ReplyKeyboardMarkup,KeyboardButton,InlineKeyboardMarkup,InlineKeyboardButton

def menu(): return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="🛍 خرید"),KeyboardButton(text="💱 فروش ارز")],[KeyboardButton(text="👛 کیف پول"),KeyboardButton(text="🎫 پشتیبانی")],[KeyboardButton(text="📈 قیمت لحظه‌ای"),KeyboardButton(text="📜 راهنما")]],resize_keyboard=True)
def products(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⭐ استارز",callback_data="buy:STARS"),InlineKeyboardButton(text="💎 پرمیوم",callback_data="premium")],[InlineKeyboardButton(text="🪙 خرید TON",callback_data="buy:TON"),InlineKeyboardButton(text="🪙 خرید TRX",callback_data="buy:TRX")]])
def admin_order(oid): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ تایید",callback_data=f"decide:yes:{oid}"),InlineKeyboardButton(text="❌ رد",callback_data=f"decide:no:{oid}")]])
def premium(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=x,callback_data=f"buy:PREMIUM_{m}M") for x,m in (("۳ ماهه",3),("۶ ماهه",6),("۱۲ ماهه",12))]])
def wallet(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="➕ درخواست شارژ",callback_data="topup")],[InlineKeyboardButton(text="📑 تاریخچه",callback_data="history")]])
def ticket(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="تیکت جدید",callback_data="ticket:new"),InlineKeyboardButton(text="تیکت‌های من",callback_data="ticket:list")]])
