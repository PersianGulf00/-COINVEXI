from aiogram import Router,F
from aiogram.filters import Command,CommandStart
from bot.keyboards.common import menu,products
from bot.filters.menu import MenuButton
router=Router()
@router.message(CommandStart())
async def start(m,db,state):
    await state.clear()
    await db.register_user(m.from_user)
    setting=await db.fetchone("SELECT value FROM settings WHERE key='welcome'")
    welcome=setting['value'] if setting else f"سلام {m.from_user.full_name}، به COINVEXISHOP خوش آمدید.\nثبت و انجام سفارش‌ها به‌صورت دستی و پس از بررسی ادمین است."
    icon=await db.fetchone("SELECT value FROM settings WHERE key='premium_emoji_id'")
    from bot.services.emoji import premium_prefix
    welcome,entities=premium_prefix(welcome,icon['value'] if icon else None)
    await m.answer(welcome,entities=entities,reply_markup=await menu(db))

@router.message(Command('cancel'))
async def cancel_flow(m,state,db):
    await state.clear()
    await m.answer('فرآیند لغو شد. برای شروع دوباره /start را بزنید.',reply_markup=await menu(db))
@router.message(MenuButton("buy"))
async def buy(m): await m.answer("محصول مورد نظر را انتخاب کنید:",reply_markup=products())
@router.message(MenuButton("prices"))
async def live_prices(m,db):
    rows=await db.fetchall("SELECT * FROM prices WHERE symbol!='USD_IRR' ORDER BY symbol")
    names={"TON":"TON","TRX":"TRX","STARS":"استارز / عدد","PREMIUM_3M":"پرمیوم ۳ ماهه","PREMIUM_6M":"پرمیوم ۶ ماهه","PREMIUM_12M":"پرمیوم ۱۲ ماهه"}
    lines=["📈 قیمت‌های فعلی (ریال):"]
    for p in rows:
        base=float(p['override'] if p['override'] is not None else p['price'])
        sell=base*(1+float(p['markup'])/100)
        lines.append(f"{names.get(p['symbol'],p['symbol'])}: {sell:,.0f} ریال"+(" | فروش ارز به ما: "+f"{base*(1-float(p['fee'])/100):,.0f} ریال" if p['symbol'] in ('TON','TRX') else ''))
    fx=await db.price('USD_IRR')
    source=await db.fetchone("SELECT value FROM settings WHERE key='live_price_source'")
    last=max((p['updated_at'] for p in rows),default='—')
    lines.extend([f"نرخ بازار USDT/IRR: {((fx or {}).get('override') if fx and fx.get('override') is not None else (fx or {}).get('price') or 0):,.0f} ریال",f"منبع: {(source or {}).get('value','آخرین نرخ ذخیره‌شده')} + نرخ TON از Fragment",f"بروزرسانی: {last}"])
    from bot.services.emoji import premium_prefix
    icon=await db.fetchone("SELECT value FROM settings WHERE key='premium_emoji_id'")
    text,entities=premium_prefix("\n".join(lines),icon['value'] if icon else None)
    await m.answer(text,entities=entities)

@router.message(MenuButton("help"))
async def help_(m,db):
    rules=await db.fetchone("SELECT value FROM settings WHERE key='rules'")
    text=rules['value'] if rules else "قیمت‌ها ممکن است تغییر کنند؛ مبلغ سفارش در زمان ثبت ثابت می‌ماند. هیچ پرداخت یا تحویلی خودکار روی بلاکچین انجام نمی‌شود."
    await m.answer(text)
