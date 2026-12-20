from aiogram import Router,F
from aiogram.filters import CommandStart
from bot.keyboards.common import menu,products
router=Router()
@router.message(CommandStart())
async def start(m,db):
    await db.register_user(m.from_user)
    setting=await db.fetchone("SELECT value FROM settings WHERE key='welcome'")
    welcome=setting['value'] if setting else f"سلام {m.from_user.full_name}، به COINVEXISHOP خوش آمدید.\nثبت و انجام سفارش‌ها به‌صورت دستی و پس از بررسی ادمین است."
    await m.answer(welcome,reply_markup=menu())
@router.message(F.text=="🛍 خرید")
async def buy(m): await m.answer("محصول مورد نظر را انتخاب کنید:",reply_markup=products())
@router.message(F.text=="📜 راهنما")
async def help_(m,db):
    rules=await db.fetchone("SELECT value FROM settings WHERE key='rules'")
    text=rules['value'] if rules else "قیمت‌ها ممکن است تغییر کنند؛ مبلغ سفارش در زمان ثبت ثابت می‌ماند. هیچ پرداخت یا تحویلی خودکار روی بلاکچین انجام نمی‌شود."
    await m.answer(text)
