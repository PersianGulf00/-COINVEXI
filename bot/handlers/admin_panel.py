import logging
from aiogram import Router,F
from aiogram.types import Message
from bot.database.db import now
from bot.keyboards.admin import admin_home,back,settings,product_list,product_actions,input_cancel,menu_editor,menu_button_actions,menu_colors
from bot.filters.menu import DEFAULTS,DEFAULT_COLORS
from bot.services.menu import send_menu
from bot.states import Flow
from bot.services.emoji import premium_prefix,strip_custom_emoji_fallback

log=logging.getLogger(__name__); router=Router()
def is_admin(uid,cfg): return uid in cfg.admin_ids
async def setting(db,key,default=''):
    row=await db.fetchone('SELECT value FROM settings WHERE key=?',(key,)); return row['value'] if row else default
async def show_home(m,db):
    stats=await db.fetchone("SELECT (SELECT COUNT(*) FROM users) users,(SELECT COUNT(*) FROM orders WHERE status='pending') pending,(SELECT COUNT(*) FROM tickets WHERE status IN ('open','answered')) tickets")
    icon=await setting(db,'premium_emoji_id')
    text=f"پنل مدیریت COINVEXISHOP\n\n👥 کاربران: {stats['users']}\n📦 سفارش‌های منتظر: {stats['pending']}\n🎫 تیکت‌های باز: {stats['tickets']}\n\nیکی از بخش‌ها را انتخاب کنید:"
    text,entities=premium_prefix(text,icon)
    await m.answer(text,entities=entities,reply_markup=admin_home())
@router.callback_query(F.data.startswith('ap:'))
async def panel_actions(c,db,config,state):
    if not is_admin(c.from_user.id,config): return await c.answer('دسترسی ندارید',show_alert=True)
    parts=c.data.split(':'); action=parts[1]
    if action=='home':
        await show_home(c.message,db)
    elif action=='stats':
        s=await db.fetchone("SELECT (SELECT COUNT(*) FROM users) users,(SELECT COUNT(*) FROM orders WHERE status='pending') pending,(SELECT COUNT(*) FROM tickets WHERE status IN ('open','answered')) tickets,(SELECT COALESCE(SUM(ABS(amount)),0) FROM transactions) volume")
        fx=await db.price('USD_IRR')
        await c.message.answer(f"آمار: کاربران {s['users']} | سفارش در انتظار {s['pending']} | تیکت باز {s['tickets']}\nگردش دفترکل: {s['volume']:,.0f} ریال\nنرخ بازار USDT/IRR: {((fx or {}).get('override') or (fx or {}).get('price') or 0):,.0f} ریال",reply_markup=back())
    elif action=='orders':
        rows=await db.fetchall("SELECT id,user_id,kind,item,total,status FROM orders WHERE status='pending' ORDER BY id DESC LIMIT 15")
        if not rows: await c.message.answer('سفارش در انتظار نداریم.',reply_markup=back())
        for r in rows:
            from bot.keyboards.common import admin_order
            await c.message.answer(f"#{r['id']} | {r['kind']} | {r['item']} | کاربر {r['user_id']}\nمبلغ: {r['total']:,.0f} ریال",reply_markup=admin_order(r['id']))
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
    elif action=='settings': await c.message.answer('تنظیمات قابل ویرایش را انتخاب کنید:',reply_markup=settings())
    elif action=='menu':
        items=[]
        for key,default in DEFAULTS.items():
            label=await setting(db,f'menu_{key}_label',default)
            visible=(await setting(db,f'menu_{key}_visible','1'))!='0'
            color=await setting(db,f'menu_{key}_color',DEFAULT_COLORS[key])
            items.append((key,label,visible,color if color!='default' else None))
        await c.message.answer('دکمه‌های پایین ربات را ویرایش کن. رنگ‌های آبی، سبز و قرمز و آیکن Custom Emoji در Bot API جدید پشتیبانی می‌شوند؛ نمایش رنگ/آیکن به نسخه‌ی تلگرام کاربر بستگی دارد. ایموجی سفارشی برای آیکن باید طبق محدودیت تلگرام برای ربات مجاز باشد.',reply_markup=menu_editor(items))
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
    elif action=='menuemoji':
        key=parts[2]
        if key not in DEFAULTS: return await c.answer('دکمه نامعتبر است',show_alert=True)
        await state.set_state(Flow.admin_emoji); await state.update_data(panel_action='menuemoji',menu_key=key)
        await c.message.answer('یک پیام دارای Custom Emoji تلگرام بفرست یا فوروارد کن تا آیکن این دکمه شود. شرط مالکیت Premium تلگرام ممکن است اعمال شود.',reply_markup=input_cancel())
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
        await c.message.answer(f"مقدار جدید برای {key} را بفرستید:",reply_markup=input_cancel())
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
        await c.message.answer(f"تیکت #{tid} | {t['status']}\n{history}\n\nپاسخ: /reply {tid} متن\nبستن: /close {tid}",reply_markup=back('tickets'))
    elif action=='emoji':
        await state.set_state(Flow.admin_emoji); await c.message.answer('یک پیام حاوی ایموجی سفارشی (Premium Custom Emoji) را بفرست یا فوروارد کن. شناسه ایموجی ذخیره می‌شود.',reply_markup=input_cancel())
    elif action=='userdelta':
        uid=int(parts[2]); direction=parts[3]
        await state.set_state(Flow.admin_input); await state.update_data(panel_action='user_delta',user_id=uid,direction=direction)
        await c.message.answer(f"مبلغ {('افزایش' if direction=='plus' else 'کاهش')} به ریال را بنویس:",reply_markup=input_cancel())
    elif action=='userblock':
        uid=int(parts[2]); u=await db.fetchone('SELECT blocked FROM users WHERE id=?',(uid,))
        if u: await db.execute('UPDATE users SET blocked=? WHERE id=?',(0 if u['blocked'] else 1,uid))
        else: return await c.answer('کاربر یافت نشد',show_alert=True)
    elif action=='cancel':
        await state.clear(); await c.message.answer('لغو شد.',reply_markup=admin_home())
    await c.answer()

@router.message(Flow.admin_emoji, lambda m: not (m.text or "").startswith("/"))
async def save_emoji(m,state,db,config):
    if not is_admin(m.from_user.id,config): return
    entities=(m.entities or [])+(m.caption_entities or [])
    custom=next((e.custom_emoji_id for e in entities if e.type=='custom_emoji'),None)
    if not custom: return await m.answer('در پیام ارسالی ایموجی سفارشی پیدا نشد. باید custom emoji تلگرام باشد، نه ایموجی استاندارد.')
    data=await state.get_data()
    if data.get('panel_action')=='menuemoji':
        key=data.get('menu_key')
        if key not in DEFAULTS: await state.clear(); return await m.answer('دکمه موردنظر نامعتبر است.')
        await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'menu_{key}_emoji',custom))
        await state.clear()
        await send_menu(m,'آیکن سفارشی ذخیره شد؛ کیبورد شما به‌روز شد. دیگر کاربران /start بزنند.',db)
        return
    await db.execute("INSERT INTO settings(key,value) VALUES('premium_emoji_id',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(custom,))
    await state.clear(); await m.answer('ایموجی Premium ذخیره و در پیام‌های پنل/خوش‌آمدگویی استفاده می‌شود.',reply_markup=admin_home())

@router.message(Flow.admin_input, lambda m: not (m.text or "").startswith("/"))
async def admin_input(m,state,db,config):
    if not is_admin(m.from_user.id,config): return
    data=await state.get_data(); action=data.get('panel_action'); raw_text=m.text or ''; text=raw_text.strip()
    if not text: return await m.answer('لطفاً ورودی را به‌صورت متن ارسال کنید.')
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
    elif action=='setting':
        key=data['setting_key']
        if key not in ('welcome','rules','payment_info','support_username'): return await m.answer('کلید تنظیمات مجاز نیست.')
        await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,text))
        await state.clear(); await m.answer('تنظیم ذخیره شد.',reply_markup=settings())
    elif action=='user_search':
        try: uid=int(text)
        except ValueError: return await m.answer('شناسه باید عددی باشد.')
        u=await db.fetchone('SELECT * FROM users WHERE id=?',(uid,))
        await state.clear()
        if not u: return await m.answer('کاربر پیدا نشد.',reply_markup=admin_home())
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
        await state.clear(); await m.answer('موجودی با ثبت دفترکل تغییر کرد.' if ok else 'تغییر موجودی ممکن نشد (کاربر ناموجود یا مانده منفی).',reply_markup=admin_home())
    elif action=='broadcast':
        await state.clear(); users=await db.fetchall('SELECT id FROM users WHERE blocked=0'); sent=failed=0
        await m.answer(f'ارسال پیام به {len(users)} کاربر شروع شد…')
        import asyncio
        for u in users:
            try: await m.bot.send_message(u['id'],text); sent+=1
            except Exception: failed+=1
            await asyncio.sleep(.04)
        await m.answer(f'ارسال پایان یافت. موفق: {sent} | ناموفق: {failed}',reply_markup=admin_home())

