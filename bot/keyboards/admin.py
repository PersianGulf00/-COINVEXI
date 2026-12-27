from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton as B

def admin_home(permissions=None,superadmin=True):
    perms=set(permissions or ('all',))
    full='all' in perms
    rows=[]
    if full or 'users' in perms: rows.append([B(text='📊 آمار',callback_data='ap:stats'),B(text='👤 کاربران',callback_data='ap:users')])
    if full or 'orders' in perms or 'wallet' in perms: rows.append([B(text='📥 سفارش‌های منتظر',callback_data='ap:orders')])
    if full or 'catalog' in perms: rows.append([B(text='💰 قیمت‌ها و نرخ ارز',callback_data='ap:prices'),B(text='🛒 محصولات',callback_data='ap:products')]); rows.append([B(text='🎁 مدیریت گیفت‌های استارزی',callback_data='ap:stargifts')])
    if full or 'tickets' in perms: rows.append([B(text='🎫 تیکت‌ها',callback_data='ap:tickets')])
    if full or 'kyc' in perms: rows.append([B(text='🛡 احراز هویت',callback_data='ap:kyc')])
    if full or 'settings' in perms: rows.append([B(text='⚙️ تنظیمات ربات',callback_data='ap:settings'),B(text='🗂 منو',callback_data='ap:menu')])
    if full or 'broadcast' in perms: rows.append([B(text='📣 پیام همگانی',callback_data='ap:broadcast')])
    if superadmin: rows.append([B(text='🛡 مدیریت دسترسی ادمین‌ها',callback_data='ap:staff')])
    return InlineKeyboardMarkup(inline_keyboard=rows or [[B(text='دسترسی فعالی ندارید',callback_data='ap:home')]])
def back(target='home'):
    return InlineKeyboardMarkup(inline_keyboard=[[B(text='⬅️ بازگشت',callback_data=f'ap:{target}')]])
def settings():
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text='👋 پیام شروع',callback_data='ap:edit:welcome'),B(text='📜 قوانین',callback_data='ap:edit:rules')],
        [B(text='💳 کارت‌های پرداخت (وب)',callback_data='ap:cards'),B(text='☎️ پشتیبانی',callback_data='ap:edit:support_username')],
        [B(text='📝 متن پیام پشتیبانی',callback_data='ap:edit:support_message')],
        [B(text='🛒 متن‌های فرایند خرید',callback_data='ap:ordertexts')],
        [B(text='💎 آدرس واریز TON',callback_data='ap:edit:ton_wallet_address')],
        [B(text='🎞 ایموجی متحرک خودکار',callback_data='ap:emoji_help'),B(text='🗂 دکمه‌های منوی پایین',callback_data='ap:menu')],
        [B(text='⬅️ منوی اصلی',callback_data='ap:home')],
    ])
def product_list(items):
    rows=[]
    for p in items:
        state='🟢' if p['buy_enabled'] else '🔴'; name='نرخ بازار USDT/IRR' if p['symbol']=='USD_IRR' else p['symbol']
        rows.append([B(text=f"{state} {name} | {p['price']:,.0f} ریال",callback_data=f"ap:item:{p['symbol']}")])
    rows.append([B(text='⬅️ منوی اصلی',callback_data='ap:home')]); return InlineKeyboardMarkup(inline_keyboard=rows)
def product_actions(symbol,p):
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text='✏️ قیمت دستی (ریال)',callback_data=f'ap:setoverride:{symbol}'),B(text='🌐 نرخ خودکار',callback_data=f'ap:clearoverride:{symbol}')],
        [B(text=f"📈 سود: {p['markup']}٪",callback_data=f'ap:setmarkup:{symbol}'),B(text=f"📉 کارمزد خرید: {p['fee']}٪",callback_data=f'ap:setfee:{symbol}')],
        [B(text=f"🛒 خرید {'روشن' if p['buy_enabled'] else 'خاموش'}",callback_data=f'ap:togglebuy:{symbol}'),B(text=f"💱 فروش {'روشن' if p['sell_enabled'] else 'خاموش'}",callback_data=f'ap:togglesell:{symbol}')],
        [B(text='📝 ویرایش توضیحات محصول',callback_data=f'ap:setdesc:{symbol}')],
        [B(text='⬅️ فهرست محصولات',callback_data='ap:products')],
    ])
def menu_editor(items):
    rows=[]; color_names={'primary':'🔵 آبی','success':'🟢 سبز','danger':'🔴 قرمز',None:'⚪ پیش‌فرض'}
    for key,label,visible,color in items:
        mark='✅ نمایش' if visible else '🚫 مخفی'; rows.append([B(text=f"{mark} | {color_names.get(color,'⚪')} | {label}",callback_data=f'ap:menubtn:{key}')])
    rows.append([B(text='⬅️ تنظیمات',callback_data='ap:settings')]); return InlineKeyboardMarkup(inline_keyboard=rows)
def menu_button_actions(key,label,visible,color):
    return InlineKeyboardMarkup(inline_keyboard=[
        [B(text='✏️ عنوان + ایموجی متحرک',callback_data=f'ap:menulabel:{key}'),B(text='🎨 تغییر رنگ',callback_data=f'ap:menucolor:{key}')],
        [B(text='🙈 مخفی‌کردن' if visible else '👁 نمایش‌دادن',callback_data=f'ap:menutoggle:{key}')],
        [B(text='↔️ جایگاه در چیدمان',callback_data=f'ap:layoutpick:{key}')],
        [B(text='⬅️ فهرست دکمه‌ها',callback_data='ap:menu')],
    ])
def menu_colors(key,current):
    labels={'primary':'🔵 آبی','success':'🟢 سبز','danger':'🔴 قرمز','default':'⚪ پیش‌فرض'}; vals=('primary','success','danger','default')
    buttons=[B(text=('☑️ ' if (current or 'default')==v else '')+labels[v],callback_data=f'ap:colorset:{key}:{v}') for v in vals]
    return InlineKeyboardMarkup(inline_keyboard=[[buttons[0],buttons[1]],[buttons[2],buttons[3]],[B(text='⬅️ برگشت',callback_data=f'ap:menubtn:{key}')]])
def input_cancel(): return InlineKeyboardMarkup(inline_keyboard=[[B(text='لغو',callback_data='ap:cancel')]])
