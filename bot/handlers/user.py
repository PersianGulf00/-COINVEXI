from aiogram import Router,F
from aiogram.filters import Command,CommandStart
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
from aiogram.exceptions import TelegramBadRequest
import logging,re,html
from bot.keyboards.common import menu,products,premium as premium_keyboard,ticket
from bot.filters.menu import MenuButton
from bot.states import Flow
from bot.handlers.kyc import show_onboarding,kyc2_button
from bot.services.product_catalog import product_details,send_product_text
from bot.services.pricing import round_to_thousand
from bot.services.emoji import send_text
from bot.database.db import now
from bot.services.admin_access import recipients
router=Router()

@router.message(CommandStart())
async def start(m,db,state):
    await state.clear(); await db.register_user(m.from_user)
    user=await db.fetchone('SELECT rules_accepted,phone,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    if not user or not user['rules_accepted'] or not user['phone']:
        return await show_onboarding(m,db,m.from_user.id)
    setting=await db.fetchone("SELECT value FROM settings WHERE key='welcome'")
    welcome=(setting['value'].strip() if setting and setting['value'] and setting['value'].strip() else f"سلام {m.from_user.full_name}، به COINVEXISHOP خوش آمدید.\nثبت و انجام سفارش‌ها به‌صورت دستی و پس از بررسی ادمین است.")
    try:
        await send_text(m,welcome,db,'welcome',reply_markup=await menu(db))
    except TelegramBadRequest:
        logging.getLogger(__name__).exception('Premium emoji rejected by Telegram; retrying with plain keyboard/text')
        await send_text(m,welcome,db,'welcome',reply_markup=await menu(db,include_custom_emoji=False))
        await m.answer('ایموجی سفارشی در این ربات مجوز استفاده ندارد؛ عنوان و رنگ دکمه‌ها اعمال شد، اما آیکن متحرک را مالک Premium ربات باید فعال کند.')

@router.message(Command('cancel'))
async def cancel_flow(m,state,db):
    await state.clear()
    user=await db.fetchone('SELECT rules_accepted,phone,kyc_level FROM users WHERE id=?',(m.from_user.id,))
    if not user or not user['rules_accepted'] or not user['phone']:
        await m.answer('فرآیند لغو شد.')
        return await show_onboarding(m,db,m.from_user.id)
    await m.answer('فرآیند لغو شد.',reply_markup=await menu(db))

@router.message(MenuButton('services'))
async def services(m): await m.answer('خدمات مجازی؛ نوع سفارش را انتخاب کنید:',reply_markup=products())

@router.message(MenuButton('ton_gram'))
async def ton_gram(m,db):
    info=await product_details(db,'TON')
    if not info: return await m.answer('قیمت تون فعلاً در دسترس نیست.')
    await send_product_text(m,info['text'],info['entities'],reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='خرید TON',callback_data='buy:TON')],[InlineKeyboardButton(text='قیمت‌های همه خدمات',callback_data='prices')]]))

@router.message(MenuButton('premium'))
async def premium(m): await m.answer('مدت اشتراک پرمیوم را انتخاب کنید:',reply_markup=premium_keyboard())

@router.message(MenuButton('stars'))
async def stars(m,db):
    info=await product_details(db,'STARS')
    if not info: return await m.answer('اطلاعات استارز فعلاً در دسترس نیست.')
    await send_product_text(m,info['text'],info['entities'],reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='ثبت سفارش استارز',callback_data='buy:STARS')]]))

@router.message(MenuButton('account'))
async def account(m,db):
    user=await db.fetchone('SELECT balance,ton_balance,blocked,kyc_level,username,full_name,created_at FROM users WHERE id=?',(m.from_user.id,))
    if not user: return await m.answer('برای ساخت حساب /start را بزنید.')
    stats=await db.fetchone("SELECT COUNT(*) AS purchases,COALESCE(SUM(total),0) AS spent FROM orders WHERE user_id=? AND kind='purchase' AND status='approved'",(m.from_user.id,))
    username='@'+user['username'] if user['username'] else 'تنظیم نشده'
    level=int(user['kyc_level'] or 0)
    text=(f"<b>👤 حساب کاربری COINVEXI</b>\n"
          f"━━━━━━━━━━━━━━━━━━\n"
          f"🪪 نام: {html.escape(user['full_name'])}\n"
          f"🆔 آیدی عددی: <code>{m.from_user.id}</code>\n"
          f"🔗 یوزرنیم: {html.escape(username)}\n"
          f"🛡 سطح احراز: <b>{level}</b>\n"
          f"━━━━━━━━━━━━━━━━━━\n"
          f"🛍 خریدهای موفق: <b>{stats['purchases']}</b>\n"
          f"💳 مجموع خرید موفق: <b>{stats['spent']:,.0f} ریال</b>\n"
          f"━━━━━━━━━━━━━━━━━━\n"
          f"💵 موجودی ریالی: <b>{user['balance']:,.0f} ریال</b>\n"
          f"💎 موجودی TON: <b>{user['ton_balance']:,.6f} TON</b>\n"
          f"📌 وضعیت حساب: <b>{'مسدود' if user['blocked'] else 'فعال'}</b>")
    keyboard_rows=[[InlineKeyboardButton(text='📦 پیگیری سفارش‌های من',callback_data='account:orders')]]
    if level<2: keyboard_rows.append(kyc2_button().inline_keyboard[0])
    await m.answer(text,parse_mode='HTML',reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard_rows))

@router.callback_query(F.data=='account:orders')
async def account_orders(c,db):
    rows=await db.fetchall('SELECT id,kind,item,quantity,total,status,created_at,reject_reason,details FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10',(c.from_user.id,))
    if not rows:
        await c.message.answer('هنوز سفارشی برای حسابت ثبت نشده است.')
        return await c.answer()
    status_names={'pending':'⏳ در انتظار بررسی','approved':'✅ تایید شده / در صف انجام','rejected':'❌ رد شده','completed':'🎉 تحویل شده'}
    kind_names={'purchase':'خرید','sell':'فروش','withdrawal':'برداشت','topup':'شارژ','crypto_deposit':'واریز رمزارز','crypto_withdrawal':'برداشت رمزارز'}
    blocks=[]
    for r in rows:
        block=(f"#{r['id']} · {kind_names.get(r['kind'],r['kind'])}\n"
               f"محصول: {r['item']} · تعداد: {r['quantity']:g}\n"
               f"مبلغ: {r['total']:,.0f} ریال\nوضعیت: {status_names.get(r['status'],r['status'])}\n"
               f"تاریخ: {r['created_at']}")
        if r['status']=='rejected' and r['reject_reason']: block+=f"\nدلیل رد: {r['reject_reason']}"
        if r['item'].startswith('STAR_GIFT_') and r['details']: block+=f"\nجزئیات گیفت: {r['details'][:350]}"
        blocks.append(block)
    await c.message.answer('📦 آخرین سفارش‌های شما (حداکثر ۱۰ مورد):\n\n'+'\n\n'.join(blocks))
    await c.answer()

@router.message(MenuButton('mediator'))
async def mediator(m):
    kb=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text='خریدارم',callback_data='mediator:buyer'),InlineKeyboardButton(text='فروشنده هستم',callback_data='mediator:seller')]
    ])
    await m.answer('برای ثبت درخواست واسطه، نقش خودت را انتخاب کن:',reply_markup=kb)

@router.callback_query(F.data.in_({'mediator:buyer','mediator:seller'}))
async def mediator_role(c,state):
    role=c.data.split(':',1)[1]
    await state.update_data(mediator_role=role)
    await state.set_state(Flow.mediator_counterparty)
    other='فروشنده' if role=='buyer' else 'خریدار'
    await c.message.answer(f'یوزرنیم تلگرام {other} را بفرست (مثلاً @username؛ بدون لینک t.me):')
    await c.answer()

@router.message(Flow.mediator_counterparty,lambda m:not (m.text or '').startswith('/'))
async def mediator_counterparty(m,state):
    raw=(m.text or '').strip()
    username=raw.removeprefix('@')
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{4,31}',username):
        return await m.answer('یوزرنیم معتبر نیست. آن را با @ یا بدون @ بفرست؛ مثل @username (۵ تا ۳۲ نویسه، بدون لینک).')
    await state.update_data(mediator_counterparty='@'+username)
    await state.set_state(Flow.mediator_details)
    await m.answer('حالا توضیحات معامله و کمکی که از واسطه می‌خواهی را کامل بنویس. لطفاً مبلغ/ارز، شرایط تحویل و هر توافق مهم را ذکر کن؛ اطلاعات حساس یا رمز عبور نفرست.')

@router.message(Flow.mediator_details,lambda m:not (m.text or '').startswith('/'))
async def mediator_details(m,state,db,config):
    details=(m.text or '').strip()
    if not details: return await m.answer('توضیحات معامله را به‌صورت متن بفرست.')
    if len(details)>3500: return await m.answer('توضیحات حداکثر ۳۵۰۰ نویسه باشد.')
    data=await state.get_data(); role=data.get('mediator_role'); other_username=data['mediator_counterparty']
    if role not in ('buyer','seller'): await state.clear(); return await m.answer('اطلاعات نقش ناقص است؛ از منوی درخواست واسطه دوباره شروع کن.')
    requester_username='@'+m.from_user.username if m.from_user.username else f'یوزرنیم ندارد (شناسه داخلی: {m.from_user.id})'
    buyer_username=requester_username if role=='buyer' else other_username
    seller_username=other_username if role=='buyer' else requester_username
    cur=await db.execute('INSERT INTO tickets(user_id,created_at,updated_at) VALUES(?,?,?)',(m.from_user.id,now(),now()))
    ticket_id=cur.lastrowid
    role_fa='خریدار' if role=='buyer' else 'فروشنده'
    body=(f'درخواست واسطه | نقش درخواست‌دهنده: {role_fa}\n'
          f'یوزرنیم خریدار: {buyer_username}\nیوزرنیم فروشنده: {seller_username}\n'
          f'توضیحات معامله:\n{details}')
    await db.execute('INSERT INTO ticket_messages(ticket_id,sender_id,body,created_at) VALUES(?,?,?,?)',(ticket_id,m.from_user.id,body,now()))
    await state.clear()
    await m.answer(f'درخواست واسطه #{ticket_id} برای بررسی دستی ارسال شد. تا تأیید مدیریت هیچ معامله‌ای انجام نمی‌شود.')
    summary=(f'🤝 درخواست واسطه #{ticket_id}\n'
             f'نقش درخواست‌دهنده: {role_fa}\n'
             f'🛍 یوزرنیم خریدار: {buyer_username}\n🏷 یوزرنیم فروشنده: {seller_username}\n'
             f'👤 درخواست‌دهنده: {m.from_user.full_name} (ID: {m.from_user.id})\n'
             f'📝 توضیحات:\n{details}')
    for admin_id in await recipients(db,config,'tickets'):
        try: await m.bot.send_message(admin_id,summary)
        except Exception: logging.getLogger(__name__).exception('ارسال درخواست واسطه برای ادمین ناموفق بود')

@router.message(MenuButton('sell_ton'))
async def sell_ton(m):
    await m.answer('ارزی که می‌خواهید به ربات بفروشید انتخاب کنید:',reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='TON / GRAM',callback_data='sell:TON'),InlineKeyboardButton(text='TRX',callback_data='sell:TRX')]]))

@router.message(MenuButton('number'))
@router.message(MenuButton('star_action'))
@router.message(MenuButton('points'))
@router.message(MenuButton('miniapp'))
@router.message(MenuButton('nft'))
async def manual_service(m):
    await m.answer('این خدمت در نسخه فعلی تحویل خودکار ندارد. برای ثبت درخواست دستی، تیکت پشتیبانی باز کنید.',reply_markup=ticket())

@router.message(Command('prices'))
async def live_prices(m,db):
    rows=await db.fetchall("SELECT * FROM prices WHERE symbol!='USD_IRR' ORDER BY symbol")
    names={"TON":"TON / GRAM","TRX":"TRX","STARS":"استارز / عدد","PREMIUM_3M":"پرمیوم ۳ ماهه","PREMIUM_6M":"پرمیوم ۶ ماهه","PREMIUM_12M":"پرمیوم ۱۲ ماهه"}
    lines=["📈 قیمت‌های فعلی (ریال):"]
    for p in rows:
        base=float(p['override'] if p['override'] is not None else p['price']); sell=round_to_thousand(base*(1+float(p['markup'])/100))
        lines.append(f"{names.get(p['symbol'],p['symbol'])}: {sell:,.0f} ریال"+(" | فروش ارز به ما پس از کارمزد: "+f"{round_to_thousand(base*(1-float(p['fee'])/100)):,.0f} ریال" if p['symbol'] in ('TON','TRX') else ''))
    fx=await db.price('USD_IRR'); source=await db.fetchone("SELECT value FROM settings WHERE key='live_price_source'")
    last=max((p['updated_at'] for p in rows),default='—')
    lines.extend([f"نرخ بازار USDT/IRR: {((fx or {}).get('override') if fx and fx.get('override') is not None else (fx or {}).get('price') or 0):,.0f} ریال",f"منبع: {(source or {}).get('value','آخرین نرخ ذخیره‌شده')} + قیمت TON از Fragment",f"بروزرسانی: {last}"])
    await m.answer("\n".join(lines))

@router.message(Command('rules'))
async def show_rules_command(m,db):
    row=await db.fetchone("SELECT value FROM settings WHERE key='rules'")
    text=row['value'] if row and row['value'].strip() else 'قوانین و شرایط در پنل مدیریت ثبت نشده است.'
    await send_text(m,'📜 قوانین و شرایط\n\n'+text,db,'rules',entity_text=text,prefix='📜 قوانین و شرایط\n\n')

@router.message(Command('help'))
async def help_(m,db):
    rules=await db.fetchone("SELECT value FROM settings WHERE key='rules'")
    text=rules['value'] if rules else "مبلغ سفارش هنگام ثبت ثابت می‌شود. سفارش‌ها و تحویل‌ها دستی و پس از بررسی ادمین انجام می‌شوند؛ پرداخت یا تحویل خودکار بلاکچینی نداریم."
    await send_text(m,text,db,'rules')


async def product_command(m,db,symbol):
    info=await product_details(db,symbol)
    if not info: return await m.answer('محصول یا قیمت فعلاً در دسترس نیست.')
    if not info['product']['buy_enabled']:
        return await send_product_text(m,info['text']+'\n\nثبت سفارش این محصول موقتاً غیرفعال است.',info['entities'])
    await send_product_text(m,info['text'],info['entities'],reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='ادامه سفارش',callback_data=f'buy:{symbol}')]]))

def product_command_handler(symbol):
    async def handler(m,db): await product_command(m,db,symbol)
    return handler

for command_name,symbol in {'ton':'TON','trx':'TRX','stars':'STARS','premium3m':'PREMIUM_3M','premium6m':'PREMIUM_6M','premium12m':'PREMIUM_12M'}.items():
    router.message.register(product_command_handler(symbol),Command(command_name))
