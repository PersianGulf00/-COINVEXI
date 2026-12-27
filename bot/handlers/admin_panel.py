import logging,json,re
from aiogram import Router,F
from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
from bot.database.db import now
from bot.keyboards.admin import admin_home,back,settings,product_list,product_actions,input_cancel,menu_editor,menu_button_actions,menu_colors
from bot.filters.menu import DEFAULTS,DEFAULT_COLORS
from bot.services.menu import send_menu
from bot.states import Flow
from bot.services.emoji import strip_custom_emoji_fallback,entities_json
from bot.services.menu_layout import get_layout,save_layout,place
from bot.services.admin_access import is_allowed,staff_permissions,PERMISSIONS
from bot.services.kyc_queue import pending_kyc,queue_keyboard
from bot.services.star_gifts import load_star_gifts,save_star_gifts

log=logging.getLogger(__name__); router=Router()
async def is_admin(uid,cfg,db,permission='all'): return await is_allowed(uid,cfg,db,permission)
def staff_permissions_keyboard(user_id,selected):
    from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
    selected=set(selected); rows=[]
    rows.append([InlineKeyboardButton(text=('✅ ' if 'all' in selected else '⬜ ')+'دسترسی کامل',callback_data=f'ap:stafftoggle:{user_id}:all')])
    for key,label in PERMISSIONS.items():
        rows.append([InlineKeyboardButton(text=('✅ ' if key in selected else '⬜ ')+label,callback_data=f'ap:stafftoggle:{user_id}:{key}')])
    rows.append([InlineKeyboardButton(text='💾 ذخیره دسترسی‌ها',callback_data=f'ap:staffsave:{user_id}')])
    rows.append([InlineKeyboardButton(text='🗑 حذف ادمین و تبدیل به کاربر عادی',callback_data=f'ap:staffremove:{user_id}')])
    rows.append([InlineKeyboardButton(text='لغو',callback_data='ap:staff')])
    return InlineKeyboardMarkup(inline_keyboard=rows)

async def setting(db,key,default=''):
    row=await db.fetchone('SELECT value FROM settings WHERE key=?',(key,)); return row['value'] if row else default
async def admin_home_for(db,config,user_id):
    permissions=await staff_permissions(db,user_id); superadmin=user_id in config.admin_ids
    return admin_home(permissions={'all'} if superadmin else permissions,superadmin=superadmin)

async def show_home(m,db,config,user_id):
    permissions=await staff_permissions(db,user_id)
    superadmin=user_id in config.admin_ids
    if superadmin or 'all' in permissions:
        stats=await db.fetchone("SELECT (SELECT COUNT(*) FROM users) users,(SELECT COUNT(*) FROM orders WHERE status='pending') pending,(SELECT COUNT(*) FROM tickets WHERE status IN ('open','answered')) tickets")
        text=f"پنل مدیریت COINVEXISHOP\n\n👥 کاربران: {stats['users']}\n📦 سفارش‌های منتظر: {stats['pending']}\n🎫 تیکت‌های باز: {stats['tickets']}\n\nیکی از بخش‌ها را انتخاب کنید:"
    else: text='پنل همکاران COINVEXI؛ بخش‌های مجاز برای شما نمایش داده شده‌اند.'
    if not superadmin and not permissions.intersection({'tickets','kyc','orders','wallet','users','catalog','settings','broadcast','all'}):
        permissions={'tickets'}
    await m.answer(text,reply_markup=admin_home(permissions={'all'} if superadmin else permissions,superadmin=superadmin))
@router.callback_query(F.data.startswith('ap:'))
async def panel_actions(c,db,config,state):
    from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
    parts=c.data.split(':'); action=parts[1]
    permission=('home' if action in ('home','cancel') else 'tickets' if action in ('tickets','ticket') else 'kyc' if action in ('kyc','kycitem') else 'users' if action in ('stats','users','userdelta','userblock') else 'wallet' if action in ('cards','orders') else 'catalog' if action in ('prices','products','item','setdesc','setoverride','setmarkup','setfee','clearoverride','togglebuy','togglesell','stargifts','giftadd','giftremove','giftprice','giftname') else 'settings' if action in ('settings','menu','menubtn','menutoggle','menulabel','menucolor','colorset','layoutpick','layoutset','edit','emoji_help','ordertexts','ordertext','orderbutton') else 'broadcast' if action=='broadcast' else 'all')
    permitted=await is_admin(c.from_user.id,config,db,permission)
    if not permitted: return await c.answer('دسترسی ندارید',show_alert=True)
    if action.startswith('staff') and c.from_user.id not in config.admin_ids:
        return await c.answer('مدیریت ادمین‌های جانبی فقط برای مالک ربات است.',show_alert=True)
    if action=='home':
        await show_home(c.message,db,config,c.from_user.id)
    elif action=='stats':
        s=await db.fetchone("SELECT (SELECT COUNT(*) FROM users) users,(SELECT COUNT(*) FROM orders WHERE status='pending') pending,(SELECT COUNT(*) FROM tickets WHERE status IN ('open','answered')) tickets,(SELECT COALESCE(SUM(ABS(amount)),0) FROM transactions) volume")
        fx=await db.price('USD_IRR')
        await c.message.answer(f"آمار: کاربران {s['users']} | سفارش در انتظار {s['pending']} | تیکت باز {s['tickets']}\nگردش دفترکل: {s['volume']:,.0f} ریال\nنرخ بازار USDT/IRR: {((fx or {}).get('override') or (fx or {}).get('price') or 0):,.0f} ریال",reply_markup=back())
    elif action=='kyc':
        rows=await pending_kyc(db)
        if not rows:
            sent=await c.message.answer('درخواست احرازِ در انتظار بررسی وجود ندارد.',reply_markup=queue_keyboard(rows))
        else:
            sent=await c.message.answer('درخواست‌های احراز در انتظار بررسی؛ برای دیدن عکس و جزئیات روی نام کاربر بزن:',reply_markup=queue_keyboard(rows))
        await state.update_data(kyc_list_message_id=sent.message_id,kyc_list_chat_id=sent.chat.id)
    elif action=='kycitem':
        try: request_id=int(parts[2])
        except (IndexError,ValueError): return await c.answer('درخواست نامعتبر است.',show_alert=True)
        row=await db.fetchone("SELECT k.id,k.user_id,k.photo_file_id,u.full_name,u.username,u.phone,u.bank_cardholder_name,u.bank_card_last4 FROM kyc_requests k JOIN users u ON u.id=k.user_id WHERE k.id=? AND k.status='pending'",(request_id,))
        if not row:
            await c.answer('این درخواست قبلاً بررسی شده یا دیگر در صف نیست.',show_alert=True)
            from bot.services.kyc_queue import refresh_queue_message
            await refresh_queue_message(c.bot,db,state)
            return
        caption=(f"احراز سطح ۲ #{row['id']}\nنام: {row['full_name']}\nیوزرنیم: @{row['username'] or 'ندارد'}\n"
                 f"شناسه کاربر: {row['user_id']}\nتلفن تأییدشده: {row['phone'] or 'ثبت نشده'}\n"
                 f"نام دارنده کارت: {row['bank_cardholder_name'] or 'ثبت نشده'}\n۴ رقم آخر کارت: {row['bank_card_last4'] or 'ندارد'}")
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        from bot.handlers.kyc import review_buttons
        if row['photo_file_id']:
            try: await c.message.answer_photo(row['photo_file_id'],caption=caption,reply_markup=review_buttons(request_id))
            except Exception:
                log.exception('Cannot retrieve KYC image reference for request %s',request_id)
                await c.message.answer(caption+'\n\nعکس در دسترس نیست؛ از کاربر بخواه درخواست را دوباره ثبت کند.',reply_markup=review_buttons(request_id))
        else:
            await c.message.answer(caption+'\n\nاین درخواست قدیمی است و شناسه عکس آن ذخیره نشده؛ برای مشاهده مدرک درخواست را مجدداً ارسال کنید.',reply_markup=review_buttons(request_id))
        await c.answer()
    elif action=='orders':
        perms=await staff_permissions(db,c.from_user.id)
        if c.from_user.id in config.admin_ids or 'all' in perms: condition=''
        elif 'orders' in perms and 'wallet' in perms: condition=''
        elif 'wallet' in perms: condition=" AND kind IN ('topup','withdrawal','crypto_deposit','crypto_withdrawal')"
        else: condition=" AND kind IN ('purchase','sell')"
        rows=await db.fetchall(f"SELECT id,user_id,kind,item,quantity,total,status,details FROM orders WHERE status='pending'{condition} ORDER BY id DESC LIMIT 15")
        if not rows: await c.message.answer('سفارش در انتظار نداریم.',reply_markup=back())
        for r in rows:
            from bot.keyboards.common import admin_order
            if r['kind'] in ('crypto_deposit','crypto_withdrawal'):
                detail=f"\n{'TXID' if r['kind']=='crypto_deposit' else 'آدرس مقصد'}: {r['details']}"
                amount=f"{r['quantity']:,.6f} TON"
            else:
                detail=f"\nشماره کارت: {r['details']}" if r['kind']=='withdrawal' and r.get('details') else ''
                amount=f"{r['total']:,.0f} ریال"
            await c.message.answer(f"#{r['id']} | {r['kind']} | {r['item']} | کاربر {r['user_id']}\nمبلغ: {amount}{detail}",reply_markup=admin_order(r['id']))
    elif action=='stargifts':
        gifts=await load_star_gifts(db)
        rows=[[InlineKeyboardButton(text=f"✏️ {g['name'][:45]}",callback_data=f"ap:giftname:{g['key']}"),InlineKeyboardButton(text=f"💰 {g['stars']}⭐",callback_data=f"ap:giftprice:{g['key']}"),InlineKeyboardButton(text='🗑',callback_data=f"ap:giftremove:{g['key']}")] for g in gifts]
        rows.append([InlineKeyboardButton(text='➕ افزودن گیفت جدید',callback_data='ap:giftadd')])
        rows.append([InlineKeyboardButton(text='⬅️ منوی اصلی',callback_data='ap:home')])
        await c.message.answer('🎁 مدیریت گیفت‌های استارزی\nبرای تغییر نام/قیمت روی دکمه‌های هر گیفت بزن. برای افزودن: نام گیفت | تعداد Stars',reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif action=='giftadd':
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='star_gift_add')
        await c.message.answer('نام گیفت و قیمت آن را این‌طور بفرست:\nنام گیفت | تعداد Stars\nمثال: 🦄 تک‌شاخ | 75',reply_markup=input_cancel())
    elif action=='giftremove':
        key=parts[2] if len(parts)>2 else ''
        gifts=await load_star_gifts(db); updated=[g for g in gifts if g['key']!=key]
        if len(updated)==len(gifts): return await c.answer('گیفت پیدا نشد.',show_alert=True)
        await save_star_gifts(db,updated); await c.answer('گیفت حذف شد.')
        gifts=await load_star_gifts(db)
        rows=[[InlineKeyboardButton(text=f"✏️ {g['name'][:45]}",callback_data=f"ap:giftname:{g['key']}"),InlineKeyboardButton(text=f"💰 {g['stars']}⭐",callback_data=f"ap:giftprice:{g['key']}"),InlineKeyboardButton(text='🗑',callback_data=f"ap:giftremove:{g['key']}")] for g in gifts]
        rows.append([InlineKeyboardButton(text='➕ افزودن گیفت جدید',callback_data='ap:giftadd')]); rows.append([InlineKeyboardButton(text='⬅️ منوی اصلی',callback_data='ap:home')])
        await c.message.edit_text('🎁 مدیریت گیفت‌های استارزی',reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    elif action=='giftprice':
        key=parts[2] if len(parts)>2 else ''
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='star_gift_price',gift_key=key)
        gift=next((g for g in await load_star_gifts(db) if g['key']==key),None)
        if not gift: return await c.answer('گیفت پیدا نشد.',show_alert=True)
        await c.message.answer(f"قیمت جدید به Stars برای {gift['name']} را بفرست:",reply_markup=input_cancel())
    elif action=='giftname':
        key=parts[2] if len(parts)>2 else ''
        gift=next((g for g in await load_star_gifts(db) if g['key']==key),None)
        if not gift: return await c.answer('گیفت پیدا نشد.',show_alert=True)
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='star_gift_name',gift_key=key)
        await c.message.answer(f"نام جدید برای «{gift['name']}» را بفرست (حداکثر ۶۴ نویسه):",reply_markup=input_cancel())
    elif action=='prices' or action=='products':
        rows=await db.fetchall("SELECT * FROM prices ORDER BY CASE WHEN symbol='USD_IRR' THEN 0 ELSE 1 END,symbol")
        await c.message.answer('قیمت‌ها بر حسب ریال. TON/TRX و USDT از API عمومی تبدیل؛ Stars و Premium از Fragment × نرخ TON:',reply_markup=product_list(rows))
    elif action=='item':
        symbol=parts[2]; p=await db.price(symbol)
        if not p: return await c.answer('محصول یافت نشد',show_alert=True)
        override='خودکار/API' if p['override'] is None else f"دستی: {p['override']:,.0f} ریال"
        if symbol=='USD_IRR': base='\nمنبع نرخ: تبدیل (IRT×۱۰)؛ در خطا، آخرین نرخ یا نوبیتکس'
        elif symbol in ('STARS','PREMIUM_3M','PREMIUM_6M','PREMIUM_12M'): base=f"\nمبنای قیمت Fragment: {p['base_ton']:,.6g} TON برای هر واحد"
        else: base=f"\nمبنای نرخ: بازار ریالی نوبیتکس | معادل تقریبی ${p['base_usd']:,.6g}"
        await c.message.answer(f"{symbol}\nقیمت جاری: {p['price']:,.0f} ریال{base}\nOverride: {override}\nآخرین بروزرسانی: {p['updated_at']}\nسود: {p['markup']}٪ | کارمزد: {p['fee']}٪",reply_markup=product_actions(symbol,p))
    elif action=='setdesc':
        symbol=parts[2]
        if symbol not in ('TON','TRX','STARS','PREMIUM_3M','PREMIUM_6M','PREMIUM_12M'):
            return await c.answer('برای این مورد توضیح محصول تعریف نشده است.',show_alert=True)
        await state.set_state(Flow.admin_product_description)
        await state.update_data(description_symbol=symbol)
        await c.message.answer(f'توضیحات {symbol} را در پیام بعدی بفرست. هرجا قیمت باید نمایش داده شود، عیناً {{{{price}}}} بنویس. برای Custom Emoji متحرک، آن را داخل همین پیام از بخش ایموجی‌های تلگرام انتخاب کن؛ ایموجی معمولی متحرک نمی‌شود. /cancel برای لغو.',reply_markup=input_cancel())
    elif action in ('setoverride','setmarkup','setfee'):
        symbol=parts[2]; await state.set_state(Flow.admin_input); await state.update_data(panel_action=action,symbol=symbol)
        prompt={'setoverride':'قیمت جدید به ریال را بفرست (۰ برای پاک‌کردن قیمت دستی).','setmarkup':'درصد سود را بفرست (عدد ۰ تا ۵۰۰).','setfee':'درصد کارمزد را بفرست (عدد ۰ تا ۵۰۰).'}[action]
        await c.message.answer(f"{symbol}: {prompt}",reply_markup=input_cancel())
    elif action in ('clearoverride','togglebuy','togglesell'):
        symbol=parts[2]; p=await db.price(symbol)
        if action=='clearoverride': await db.execute('UPDATE prices SET override=NULL WHERE symbol=?',(symbol,))
        elif p:
            col='buy_enabled' if action=='togglebuy' else 'sell_enabled'; await db.execute(f'UPDATE prices SET {col}=? WHERE symbol=?',(0 if p[col] else 1,symbol))
        p=await db.price(symbol); await c.message.answer(f"تنظیم بروزرسانی شد: {symbol}",reply_markup=product_actions(symbol,p))
    elif action=='staff':
        rows=await db.fetchall('SELECT user_id,permissions FROM staff_admins ORDER BY user_id')
        registered={row['id'] for row in await db.fetchall('SELECT id FROM users')}
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        kb=[[InlineKeyboardButton(text='➕ افزودن ادمین با آیدی عددی',callback_data='ap:staffadd')]]
        for item in rows:
            try: selected=set(json.loads(item['permissions'] or '[]'))
            except (ValueError,TypeError): selected=set()
            label='دسترسی کامل' if 'all' in selected else '، '.join(PERMISSIONS.get(x,x) for x in sorted(selected)) or 'بدون مجوز'
            start_status='✅ آماده دریافت پیام' if item['user_id'] in registered else '⚠️ باید /start بزند'
            kb.append([InlineKeyboardButton(text=f"{item['user_id']} · {label[:20]} · {start_status}",callback_data=f"ap:staffedit:{item['user_id']}")])
        kb.append([InlineKeyboardButton(text='بازگشت',callback_data='ap:home')])
        await c.message.answer('برای هر ادمین می‌توانی چند مجوز انتخاب کنی. برای دریافت عکس احراز، همکار باید دست‌کم یک‌بار /start را در ربات بزند؛ وضعیت دریافت در کنار آیدی نشان داده شده است. ADMIN_IDS همیشه مالک اصلی با دسترسی کامل می‌ماند.',reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))
    elif action=='staffadd':
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='staff_add_id')
        await c.message.answer('آیدی عددی تلگرام ادمین جدید را بفرست:')
    elif action=='staffedit':
        uid=int(parts[2]); exists=await db.fetchone('SELECT user_id FROM staff_admins WHERE user_id=?',(uid,))
        if not exists: return await c.answer('ادمین پیدا نشد.',show_alert=True)
        selected=await staff_permissions(db,uid)
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='staff_permissions',staff_target=uid,staff_selected=sorted(selected))
        await c.message.answer(f'مجوزهای ادمین {uid} را انتخاب کن؛ چند مورد قابل انتخاب است:',reply_markup=staff_permissions_keyboard(uid,selected))
    elif action=='stafftoggle':
        uid=int(parts[2]); permission_key=parts[3]
        if permission_key!='all' and permission_key not in PERMISSIONS: return await c.answer('مجوز نامعتبر است.',show_alert=True)
        data=await state.get_data()
        if data.get('panel_action')!='staff_permissions' or data.get('staff_target')!=uid: return await c.answer('نشست ویرایش منقضی شده؛ از پنل دوباره وارد شو.',show_alert=True)
        selected=set(data.get('staff_selected',[]))
        if permission_key=='all': selected=set() if 'all' in selected else {'all'}
        else:
            selected.discard('all')
            if permission_key in selected: selected.remove(permission_key)
            else: selected.add(permission_key)
        await state.update_data(staff_selected=sorted(selected))
        await c.message.answer('مجوزهای انتخاب‌شده:',reply_markup=staff_permissions_keyboard(uid,selected))
    elif action=='staffsave':
        uid=int(parts[2]); data=await state.get_data()
        if data.get('panel_action')!='staff_permissions' or data.get('staff_target')!=uid: return await c.answer('نشست ویرایش منقضی شده؛ از پنل دوباره وارد شو.',show_alert=True)
        selected=set(data.get('staff_selected',[]))
        if uid in config.admin_ids: return await c.answer('مالک اصلی قابل تغییر از این بخش نیست.',show_alert=True)
        await db.execute('INSERT INTO staff_admins(user_id,permissions,added_by,created_at) VALUES(?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET permissions=excluded.permissions,added_by=excluded.added_by,created_at=excluded.created_at',(uid,json.dumps(sorted(selected)),c.from_user.id,now()))
        await state.clear(); await c.message.answer('مجوزها ذخیره شدند.',reply_markup=back('staff'))
    elif action=='staffremove':
        uid=int(parts[2])
        if uid in config.admin_ids: return await c.answer('مالک اصلی داخل ADMIN_IDS است و از پنل همکاران حذف نمی‌شود.',show_alert=True)
        await db.execute('DELETE FROM staff_admins WHERE user_id=?',(uid,))
        await state.clear(); await c.message.answer(f'دسترسی ادمین {uid} کاملاً حذف شد؛ از این لحظه به‌عنوان کاربر عادی شناخته می‌شود.',reply_markup=back('staff'))
    elif action=='settings': await c.message.answer('تنظیمات قابل ویرایش را انتخاب کنید:',reply_markup=settings())
    elif action=='ordertexts':
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        choices=[('order_warning','⚠️ هشدار/قوانین خرید'),('order_quantity','🔢 درخواست مقدار سفارش'),('order_checkout','💳 خلاصه و انتخاب پرداخت'),('premium_recipient','👤 انتخاب گیرنده پرمیوم'),('premium_payment','💰 پیام پرداخت پرمیوم'),('order_payment','🏦 پیام پرداخت دستی')]
        choices.extend([('button:wallet','🔘 عنوان دکمه پرداخت کیف پول'),('button:manual','🔘 عنوان دکمه پرداخت دستی')])
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label,callback_data=(f'ap:orderbutton:{key.split(":")[1]}' if key.startswith('button:') else f'ap:ordertext:{key}'))] for key,label in choices]+[[InlineKeyboardButton(text='بازگشت',callback_data='ap:settings')]])
        await c.message.answer('متن‌های پیش‌فرض را برای کاربر دلخواه کن. می‌توانی Custom Emoji واقعی تلگرام را در متن ارسالی قرار بدهی.',reply_markup=kb)
    elif action=='orderbutton':
        button=parts[2]
        if button not in ('wallet','manual'): return await c.answer('دکمه نامعتبر است.',show_alert=True)
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='order_button_label',setting_key=f'order_{button}_button')
        await c.message.answer('عنوان دکمه را بفرست؛ برای ایموجی Premium، خود Custom Emoji واقعی را همراه متن در همان پیام انتخاب کن. شناسه‌ی ایموجی به‌صورت آیکن دکمه ذخیره می‌شود. حداکثر ۶۴ نویسه؛ بدون ایموجی ویژه، آیکن قبلی پاک می‌شود.')
    elif action=='ordertext':
        key=parts[2]
        allowed={'order_warning','order_quantity','order_checkout','premium_recipient','premium_payment','order_payment'}
        if key not in allowed: return await c.answer('متن نامعتبر است.',show_alert=True)
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='ordertext',setting_key=key)
        await c.message.answer('متن دلخواه را بفرست؛ Custom Emoji را از خود پنل ایموجی تلگرام انتخاب کن. متغیرهای قابل استفاده: خلاصه خرید {item} {target} {total}؛ پرداخت دستی {total} {card} {holder}؛ پرمیوم {period} {target} {total} {card} {holder}. هشدار و درخواست مقدار متن ثابت‌اند. برای بازگشت /cancel را بزن.')
    elif action=='cards':
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        await c.message.answer('مدیریت شماره کارت‌ها، نام دارنده و انتخاب کارت فعال در پنل وب انجام می‌شود.',reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='بازکردن پنل کارت‌ها',url='https://vortexnett.shop')],[InlineKeyboardButton(text='بازگشت',callback_data='ap:settings')]]))
    elif action=='menu':
        items=[]
        for key,default in DEFAULTS.items():
            label=await setting(db,f'menu_{key}_label',default)
            visible=(await setting(db,f'menu_{key}_visible','1'))!='0'
            color=await setting(db,f'menu_{key}_color',DEFAULT_COLORS[key])
            items.append((key,label,visible,color if color!='default' else None))
        await c.message.answer('چیدمان ردیف‌ها را با «جایگاه در چیدمان» هر دکمه کنترل کن: هر ردیف می‌تواند تک‌دکمه یا دو دکمه‌ی چپ/راست باشد. رنگ و ایموجی سفارشی هم از تنظیم همان دکمه قابل تغییر است.',reply_markup=menu_editor(items))
    elif action=='layoutpick':
        key=parts[2]
        if key not in DEFAULTS: return await c.answer('دکمه نامعتبر است',show_alert=True)
        rows=await get_layout(db)
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        buttons=[]
        for ri,row in enumerate(rows):
            for ci in (0,1):
                if ci==1 and len(row)<2: continue
                title=' + '.join(await setting(db,f'menu_{k}_label',DEFAULTS[k]) for k in row)
                buttons.append([InlineKeyboardButton(text=f"ردیف {ri+1}، {'چپ' if ci==0 else 'راست'}: {title[:35]}",callback_data=f'ap:layoutset:{key}:{ri}:{ci}')])
        buttons.append([InlineKeyboardButton(text='ردیف تازه، تک‌دکمه',callback_data=f'ap:layoutset:{key}:{len(rows)}:0')])
        buttons.append([InlineKeyboardButton(text='ردیف تازه، سمت راست',callback_data=f'ap:layoutset:{key}:{len(rows)}:1')])
        buttons.append([InlineKeyboardButton(text='⬅️ برگشت',callback_data=f'ap:menubtn:{key}')])
        await c.message.answer('جایگاه را انتخاب کن. هر ردیف Reply Keyboard حداکثر دو دکمه دارد؛ «چپ/راست» ترتیب دقیق را تعیین می‌کند. اگر جایگاه اشغال باشد، دکمه‌ی قبلی به ردیف مستقل بعدی منتقل می‌شود.',reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    elif action=='layoutset':
        key=parts[2]
        if key not in DEFAULTS: return await c.answer('دکمه نامعتبر است',show_alert=True)
        try: rows=place(await get_layout(db),key,int(parts[3]),int(parts[4]))
        except (ValueError,IndexError): return await c.answer('جایگاه نامعتبر است',show_alert=True)
        await save_layout(db,rows)
        await send_menu(c.message,'چیدمان ذخیره و روی حساب شما اعمال شد؛ کاربران دیگر با /start چیدمان را دریافت می‌کنند.',db)
        await c.message.answer('برای چیدمان دکمه‌ی دیگری جایگاهش را انتخاب کن:',reply_markup=menu_editor([(k,await setting(db,f'menu_{k}_label',d),(await setting(db,f'menu_{k}_visible','1'))!='0',None) for k,d in DEFAULTS.items()]))
    elif action=='menubtn':
        key=parts[2]
        if key not in DEFAULTS: return await c.answer('دکمه نامعتبر است',show_alert=True)
        label=await setting(db,f'menu_{key}_label',DEFAULTS[key]); visible=(await setting(db,f'menu_{key}_visible','1'))!='0'
        color=await setting(db,f'menu_{key}_color',DEFAULT_COLORS[key]); emoji=await setting(db,f'menu_{key}_emoji','')
        await c.message.answer(f"دکمه: {label}\nوضعیت: {'نمایش' if visible else 'مخفی'}\nرنگ: {color}\nآیکن ایموجی سفارشی: {'ثبت‌شده' if emoji else 'ندارد'}",reply_markup=menu_button_actions(key,label,visible,color))
    elif action=='menulabel':
        key=parts[2]
        if key not in DEFAULTS: return await c.answer('دکمه نامعتبر است',show_alert=True)
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='menulabel',menu_key=key)
        await c.message.answer('عنوان دکمه را به‌صورت یک پیام بنویس. اگر ایموجی متحرک Premium را همراه متن بفرستی، شناسه‌اش خودکار از همان پیام گرفته و به‌عنوان آیکن دکمه ثبت می‌شود؛ نیازی به واردکردن شناسه یا فرستادن در جای دیگر نیست.',reply_markup=input_cancel())
    elif action=='menucolor':
        key=parts[2]
        if key not in DEFAULTS: return await c.answer('دکمه نامعتبر است',show_alert=True)
        color=await setting(db,f'menu_{key}_color',DEFAULT_COLORS[key])
        await c.message.answer('رنگ پس‌زمینه‌ی دکمه را انتخاب کن:',reply_markup=menu_colors(key,color))
    elif action=='colorset':
        key,color=parts[2],parts[3]
        if key not in DEFAULTS or color not in ('primary','success','danger','default'): return await c.answer('انتخاب نامعتبر است',show_alert=True)
        await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'menu_{key}_color',color))
        await send_menu(c.message,'رنگ ذخیره شد؛ کیبورد حساب شما بروزرسانی شد. برای کاربران دیگر /start بزنند.',db)
        label=await setting(db,f'menu_{key}_label',DEFAULTS[key]); visible=(await setting(db,f'menu_{key}_visible','1'))!='0'; emoji=await setting(db,f'menu_{key}_emoji','')
        await c.message.answer('تنظیم همین دکمه:',reply_markup=menu_button_actions(key,label,visible,color))
    elif action=='menutoggle':
        key=parts[2]
        if key not in DEFAULTS: return await c.answer('دکمه نامعتبر است',show_alert=True)
        current=(await setting(db,f'menu_{key}_visible','1'))!='0'
        await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'menu_{key}_visible','0' if current else '1'))
        label=await setting(db,f'menu_{key}_label',DEFAULTS[key]); new_visible=not current
        await send_menu(c.message,'کیبورد جدید روی حساب شما اعمال شد. سایر کاربران برای دریافت آن /start را بزنند.',db)
        await c.message.answer('ویرایش همین دکمه:',reply_markup=menu_button_actions(key,label,new_visible,await setting(db,f'menu_{key}_color',DEFAULT_COLORS[key])))
    elif action=='edit':
        key=parts[2]; await state.set_state(Flow.admin_input); await state.update_data(panel_action='setting',setting_key=key)
        await c.message.answer('آدرس عمومی کیف پول TON برای دریافت واریزی‌ها را بفرستید:' if key=='ton_wallet_address' else f"مقدار جدید برای {key} را بفرستید:",reply_markup=input_cancel())
    elif action=='broadcast':
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='broadcast')
        await c.message.answer('متن پیام همگانی را بفرستید. برای لغو، دکمه لغو را بزنید.',reply_markup=input_cancel())
    elif action=='users':
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='user_search')
        await c.message.answer('شناسه عددی کاربر را بفرستید:',reply_markup=input_cancel())
    elif action=='tickets':
        rows=await db.fetchall("SELECT id,user_id,status,updated_at FROM tickets WHERE status IN ('open','answered') ORDER BY id DESC LIMIT 15")
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"تیکت #{r['id']} | {r['status']} | کاربر {r['user_id']}",callback_data=f"ap:ticket:{r['id']}")] for r in rows]+[[InlineKeyboardButton(text='بازگشت',callback_data='ap:home')]])
        await c.message.answer('تیکت‌های فعال:' if rows else 'تیکت بازی وجود ندارد.',reply_markup=kb)
    elif action=='ticket':
        tid=int(parts[2]); t=await db.fetchone('SELECT * FROM tickets WHERE id=?',(tid,))
        if not t: return await c.answer('تیکت یافت نشد',show_alert=True)
        msgs=await db.fetchall('SELECT sender_id,body,created_at FROM ticket_messages WHERE ticket_id=? ORDER BY id',(tid,))
        history='\n'.join(f"{'ادمین' if x['sender_id'] in config.admin_ids else 'کاربر'}: {x['body'] or 'فایل'}" for x in msgs)
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='✉️ پاسخ به مشتری',callback_data=f'ticket:reply:{tid}')],[InlineKeyboardButton(text='بازگشت به تیکت‌ها',callback_data='ap:tickets')]])
        await c.message.answer(f"تیکت #{tid} | {t['status']}\n{history}",reply_markup=kb)
    elif action=='emoji_help':
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='انتخاب دکمه و ویرایش عنوان',callback_data='ap:menu')],[InlineKeyboardButton(text='بازگشت',callback_data='ap:settings')]])
        await c.message.answer('برای استفاده از ایموجی متحرک، وارد «دکمه‌های منوی پایین» شو، دکمه را انتخاب کن و «عنوان + ایموجی متحرک» را بزن. متن و خود Custom Emoji را در یک پیام بفرست؛ ربات entity ایموجی را خودکار استخراج می‌کند و آیکن اصلی را روی دکمه می‌گذارد. نیازی به شناسه یا آپلود جداگانه نیست.',reply_markup=kb)
    elif action=='userdelta':
        uid=int(parts[2]); direction=parts[3]
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='user_delta',user_id=uid,direction=direction)
        await c.message.answer(f"مبلغ {('افزایش' if direction=='plus' else 'کاهش')} به ریال را بنویس:",reply_markup=input_cancel())
    elif action=='userblock':
        uid=int(parts[2]); u=await db.fetchone('SELECT blocked FROM users WHERE id=?',(uid,))
        if u: await db.execute('UPDATE users SET blocked=? WHERE id=?',(0 if u['blocked'] else 1,uid))
        else: return await c.answer('کاربر یافت نشد',show_alert=True)
    elif action=='cancel':
        await state.clear(); await c.message.answer('لغو شد.',reply_markup=await admin_home_for(db,config,c.from_user.id))
    await c.answer()

@router.message(Flow.admin_product_description,lambda m:not (m.text or '').startswith('/'))
async def save_product_description(m,state,db,config):
    if not await is_admin(m.from_user.id,config,db,'catalog'): return
    text=m.text or ''
    if not text.strip(): return await m.answer('توضیحات را به‌صورت متن بفرست.')
    if len(text)>1500: return await m.answer('توضیحات حداکثر ۱۵۰۰ نویسه باشد.')
    data=await state.get_data(); symbol=data.get('description_symbol')
    if symbol not in ('TON','TRX','STARS','PREMIUM_3M','PREMIUM_6M','PREMIUM_12M'): await state.clear(); return await m.answer('محصول نامعتبر است؛ دوباره /setdesc را بزن.')
    entities=[]
    for e in (m.entities or []):
        kind=getattr(e.type,'value',str(e.type))
        if kind=='custom_emoji' and getattr(e,'custom_emoji_id',None): entities.append({'offset':int(e.offset),'length':int(e.length),'custom_emoji_id':str(e.custom_emoji_id)})
    await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'product_{symbol}_description',text))
    if entities: await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'product_{symbol}_entities',json.dumps(entities,ensure_ascii=False)))
    else: await db.execute('DELETE FROM settings WHERE key=?',(f'product_{symbol}_entities',))
    await state.clear(); await m.answer(f'توضیحات {symbol} ذخیره شد. Custom Emoji: {"ثبت شد" if entities else "در این متن نبود"}.')

@router.message(Flow.admin_input, lambda m: not (m.text or "").startswith("/"))
async def admin_input(m,state,db,config):
    from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
    data=await state.get_data(); action=data.get('panel_action')
    permission='catalog' if action in ('setoverride','setmarkup','setfee','star_gift_add','star_gift_price','star_gift_name') else 'settings' if action in ('menulabel','setting','inline_button_emoji','ordertext','order_button_label') else 'users' if action in ('user_delta','user_delta_reason') else 'broadcast' if action=='broadcast' else 'all'
    if action=='staff_add_id':
        if m.from_user.id not in config.admin_ids: return
    elif not await is_admin(m.from_user.id,config,db,permission): return
    raw_text=m.text or ''; text=raw_text.strip()
    if not text: return await m.answer('لطفاً ورودی را به‌صورت متن ارسال کنید.')
    if action=='star_gift_add':
        try: name,price=text.rsplit('|',1); name=name.strip(); price=int(price.strip())
        except (ValueError,TypeError): return await m.answer('قالب درست: نام گیفت | تعداد Stars\nمثال: 🦄 تک‌شاخ | 75')
        if not name or len(name)>64 or not 1<=price<=100000: return await m.answer('نام حداکثر ۶۴ نویسه و قیمت باید بین ۱ تا ۱۰۰٬۰۰۰ Stars باشد.')
        import secrets
        gifts=await load_star_gifts(db); key='custom_'+secrets.token_hex(4)
        gifts.append({'key':key,'name':name,'stars':price,'item':f'STAR_GIFT_{key.upper()}'})
        await save_star_gifts(db,gifts); await state.clear()
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='🎁 باز کردن مدیریت گیفت‌ها',callback_data='ap:stargifts')]])
        return await m.answer(f'گیفت «{name}» با قیمت {price} Stars اضافه شد.',reply_markup=kb)
    if action=='star_gift_price':
        try: price=int(text)
        except ValueError: return await m.answer('قیمت را به عدد صحیح Stars بفرست.')
        if not 1<=price<=100000: return await m.answer('قیمت باید بین ۱ تا ۱۰۰٬۰۰۰ Stars باشد.')
        gifts=await load_star_gifts(db); key=data.get('gift_key'); gift=next((g for g in gifts if g['key']==key),None)
        if not gift: await state.clear(); return await m.answer('گیفت پیدا نشد؛ فهرست را دوباره باز کن.')
        gift['stars']=price; await save_star_gifts(db,gifts); await state.clear()
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='🎁 باز کردن مدیریت گیفت‌ها',callback_data='ap:stargifts')]])
        return await m.answer(f'قیمت «{gift["name"]}» به {price} Stars تغییر کرد.',reply_markup=kb)
    if action=='star_gift_name':
        name=text.strip()
        if not name or len(name)>64: return await m.answer('نام گیفت باید بین ۱ تا ۶۴ نویسه باشد.')
        gifts=await load_star_gifts(db); key=data.get('gift_key'); gift=next((g for g in gifts if g['key']==key),None)
        if not gift: await state.clear(); return await m.answer('گیفت پیدا نشد؛ فهرست را دوباره باز کن.')
        gift['name']=name; await save_star_gifts(db,gifts); await state.clear()
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='🎁 باز کردن مدیریت گیفت‌ها',callback_data='ap:stargifts')]])
        return await m.answer(f'نام گیفت به «{name}» تغییر کرد.',reply_markup=kb)
    if action=='staff_add_id':
        if not text.isdecimal() or int(text)<=0: return await m.answer('آیدی باید عدد صحیح مثبت باشد.')
        uid=int(text)
        if uid in config.admin_ids: return await m.answer('این آیدی از قبل مالک اصلی و عضو ADMIN_IDS است.')
        await state.update_data(panel_action='staff_permissions',staff_target=uid,staff_selected=[])
        return await m.answer(f'مجوزهای آیدی {uid} را انتخاب کن؛ چند مورد قابل انتخاب است:',reply_markup=staff_permissions_keyboard(uid,[]))
    if action in ('setoverride','setmarkup','setfee'):
        try: value=float(text.replace(',',''))
        except ValueError: return await m.answer('مقدار باید عددی باشد.')
        symbol=data['symbol']
        if value<0 or (action!='setoverride' and value>500): return await m.answer('قیمت باید مثبت و درصد بین ۰ تا ۵۰۰ باشد.')
        if action=='setoverride':
            if value==0: await db.execute('UPDATE prices SET override=NULL WHERE symbol=?',(symbol,))
            else: await db.update_price(symbol,override=value)
        elif action=='setmarkup': await db.update_price(symbol,markup=value)
        else: await db.update_price(symbol,fee=value)
        await state.clear(); p=await db.price(symbol); await m.answer(f"تنظیم {symbol} ذخیره شد.",reply_markup=product_actions(symbol,p))
    elif action=='menulabel':
        key=data.get('menu_key')
        if key not in DEFAULTS: return await m.answer('کلید دکمه نامعتبر است.')
        label,custom_id=strip_custom_emoji_fallback(raw_text,m.entities)
        label=label.strip()
        if not label: return await m.answer('عنوان دکمه نمی‌تواند خالی باشد؛ متن و ایموجی متحرک را در همان پیام بفرست.')
        if len(label)>64: return await m.answer('عنوان دکمه حداکثر ۶۴ نویسه باشد.')
        await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'menu_{key}_label',label))
        if custom_id:
            await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'menu_{key}_emoji',custom_id))
        await state.clear()
        if custom_id:
            result='عنوان و Custom Emoji از همان پیام ذخیره شد.'
        else:
            result='عنوان ذخیره شد، اما پیام Custom Emoji متحرک نداشت. ایموجی معمولی/استیکر به آیکن متحرک دکمه تبدیل نمی‌شود؛ خود Custom Emoji Premium را در همان پیام عنوان انتخاب کن.'
        applied=await send_menu(m,result+' کیبورد شما بروزرسانی شد؛ کاربران دیگر /start بزنند.',db)
        if custom_id and not applied:
            await m.answer('تلگرام آیکن سفارشی را برای این ربات نپذیرفت؛ مالک ربات باید Premium فعال داشته باشد یا محدودیت مجوزهای بات/نام کاربری را برطرف کند. عنوان و رنگ دکمه حفظ شد، اما این نسخه کیبورد را بدون آیکن متحرک فرستاد.')
        items=[]
        for k,default in DEFAULTS.items():
            color=await setting(db,f'menu_{k}_color',DEFAULT_COLORS[k])
            items.append((k,await setting(db,f'menu_{k}_label',default),(await setting(db,f'menu_{k}_visible','1'))!='0',color if color!='default' else None))
        await m.answer('ویرایش دکمه‌های منو:',reply_markup=menu_editor(items))
    elif action=='inline_button_emoji':
        _,custom_id=strip_custom_emoji_fallback(raw_text,m.entities)
        if not custom_id: return await m.answer('پیامت Custom Emoji entity نداشت؛ خود ایموجی متحرک تلگرام را داخل همان پیام انتخاب و بفرست.')
        await db.execute("INSERT INTO settings(key,value) VALUES('inline_button_emoji_id',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(custom_id,))
        await state.clear(); await m.answer('Custom Emoji برای آیکن تمام دکمه‌های داخل پیام ثبت شد. از پنل وب می‌توانی آیکن سراسری را پاک کنی.')
    elif action=='order_button_label':
        key=data.get('setting_key')
        if key not in ('order_wallet_button','order_manual_button'): return await m.answer('دکمه نامعتبر است.')
        label,custom_id=strip_custom_emoji_fallback(raw_text,m.entities)
        if len(label)>64: return await m.answer('عنوان دکمه حداکثر ۶۴ نویسه باشد.')
        if not label: return await m.answer('متن عنوان را هم کنار Custom Emoji بنویس؛ فقط ایموجی برای عنوان دکمه کافی نیست.')
        await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,label))
        emoji_key=f'{key}_emoji'
        if custom_id: await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(emoji_key,custom_id))
        else: await db.execute('DELETE FROM settings WHERE key=?',(emoji_key,))
        await state.clear(); await m.answer('عنوان ذخیره شد'+(' و Custom Emoji Premium برای آیکن ثبت شد.' if custom_id else ' و آیکن ویژه پاک شد.'),reply_markup=settings())
    elif action=='ordertext':
        key=data.get('setting_key')
        allowed={'order_warning','order_quantity','order_checkout','premium_recipient','premium_payment','order_payment'}
        if key not in allowed: return await m.answer('متن نامعتبر است.')
        entity_json=entities_json(raw_text,m.entities)
        await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,raw_text))
        if json.loads(entity_json): await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'{key}_entities',entity_json))
        else: await db.execute('DELETE FROM settings WHERE key=?',(f'{key}_entities',))
        await state.clear(); await m.answer('متن خرید ذخیره شد؛ Custom Emojiهای واقعی تلگرام نیز در صورت وجود ثبت شدند.',reply_markup=settings())
    elif action=='setting':
        key=data['setting_key']
        if key not in ('welcome','rules','payment_info','support_username','support_message','ton_wallet_address'): return await m.answer('کلید تنظیمات مجاز نیست.')
        if key=='ton_wallet_address' and not re.fullmatch(r'[A-Za-z0-9:_-]{30,100}',text): return await m.answer('آدرس TON معتبر به نظر نمی‌رسد؛ آدرس کامل عمومی را بدون فاصله بفرست.')
        value=text if key=='ton_wallet_address' else raw_text
        await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,value))
        entity_json=entities_json(raw_text,m.entities) if key!='ton_wallet_address' else '[]'
        detected=json.loads(entity_json)
        if detected: await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'{key}_entities',entity_json))
        else: await db.execute('DELETE FROM settings WHERE key=?',(f'{key}_entities',))
        await state.clear()
        result='آدرس دریافت TON ذخیره شد.' if key=='ton_wallet_address' else (f'تنظیم ذخیره شد؛ {len(detected)} Custom Emoji واقعی شناسایی و ذخیره شد.' if detected else 'متن ذخیره شد، اما هیچ Custom Emoji واقعی در پیام تشخیص داده نشد؛ ایموجی‌های معمولی/کپی‌شده از وب متحرک نخواهند شد.')
        await m.answer(result,reply_markup=settings())
    elif action=='user_search':
        try: uid=int(text)
        except ValueError: return await m.answer('شناسه باید عددی باشد.')
        u=await db.fetchone('SELECT * FROM users WHERE id=?',(uid,))
        await state.clear()
        if not u: return await m.answer('کاربر پیدا نشد.',reply_markup=await admin_home_for(db,config,m.from_user.id))
        from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='➕ افزایش موجودی',callback_data=f'ap:userdelta:{uid}:plus'),InlineKeyboardButton(text='➖ کاهش موجودی',callback_data=f'ap:userdelta:{uid}:minus')],[InlineKeyboardButton(text='🔒 مسدود/آزاد',callback_data=f'ap:userblock:{uid}')],[InlineKeyboardButton(text='بازگشت',callback_data='ap:home')]])
        await m.answer(f"{u['full_name']} | @{u['username'] or '-'}\nID: {uid}\nموجودی: {u['balance']:,.0f} ریال\nمسدود: {bool(u['blocked'])}",reply_markup=kb)
    elif action=='user_delta':
        try: amount=float(text.replace(',',''))
        except ValueError: return await m.answer('مبلغ باید عددی باشد.')
        uid=int(data['user_id']); delta=amount if data['direction']=='plus' else -amount
        if amount<=0: return await m.answer('مبلغ باید مثبت باشد.')
        await state.update_data(panel_action='user_delta_reason',delta=delta)
        await m.answer('دلیل تغییر موجودی را بنویس:')
    elif action=='user_delta_reason':
        ok=await db.change_balance(int(data['user_id']),float(data['delta']),text)
        await state.clear(); await m.answer('موجودی با ثبت دفترکل تغییر کرد.' if ok else 'تغییر موجودی ممکن نشد (کاربر ناموجود یا مانده منفی).',reply_markup=await admin_home_for(db,config,m.from_user.id))
    elif action=='broadcast':
        await state.clear(); users=await db.fetchall('SELECT id FROM users WHERE blocked=0'); sent=failed=0
        await m.answer(f'ارسال پیام به {len(users)} کاربر شروع شد…')
        import asyncio
        for u in users:
            try: await m.bot.send_message(u['id'],text); sent+=1
            except Exception: failed+=1
            await asyncio.sleep(.04)
        await m.answer(f'ارسال پایان یافت. موفق: {sent} | ناموفق: {failed}',reply_markup=await admin_home_for(db,config,m.from_user.id))

