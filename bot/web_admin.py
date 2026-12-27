"""Owner web console. Bind behind an HTTPS reverse proxy; never expose its port publicly without TLS/firewall."""
import asyncio, hashlib, hmac, json, math, os, re, secrets, time
import aiohttp
from aiohttp import web
from bot.database import Database
from bot.database.db import now
from bot.filters.menu import DEFAULTS, DEFAULT_COLORS
from bot.services.menu_layout import get_layout, save_layout
from bot.services.product_catalog import DEFAULT_DESCRIPTIONS,COMMANDS
from bot.services.kyc_storage import kyc_photo_path,store_photo_bytes,MAX_KYC_PHOTO_BYTES

ROOT=os.path.join(os.path.dirname(__file__),'web')
COOKIE='coinvexi_owner'

def create_app(db, cfg):
    password=os.getenv('WEB_ADMIN_PASSWORD','').strip()
    secret=os.getenv('WEB_ADMIN_SECRET','').strip()
    if not password or len(password)<14: raise RuntimeError('WEB_ADMIN_PASSWORD باید حداقل ۱۴ نویسه و در .env تنظیم شود')
    if len(secret)<32: raise RuntimeError('WEB_ADMIN_SECRET باید رشته‌ای تصادفی با حداقل ۳۲ نویسه باشد')
    secure=os.getenv('WEB_COOKIE_SECURE','1')=='1'
    def token():
        body=f'{int(time.time())}:{secrets.token_urlsafe(24)}'
        sig=hmac.new(secret.encode(),body.encode(),hashlib.sha256).hexdigest()
        return body+'.'+sig
    def valid(request):
        raw=request.cookies.get(COOKIE,''); body,sep,sig=raw.rpartition('.')
        if not sep or not hmac.compare_digest(sig,hmac.new(secret.encode(),body.encode(),hashlib.sha256).hexdigest()): return False
        try: return int(time.time())-int(body.split(':',1)[0])<8*3600
        except (ValueError,IndexError): return False
    @web.middleware
    async def auth(request,handler):
        if request.path in ('/api/login','/api/health') or request.path.startswith('/assets/') or request.path=='/':
            if request.path=='/' and not valid(request): return web.FileResponse(os.path.join(ROOT,'login.html'))
            if request.path=='/' and valid(request): return web.FileResponse(os.path.join(ROOT,'index.html'))
            return await handler(request)
        if not valid(request): return web.json_response({'error':'اجازه دسترسی ندارید'},status=401)
        if request.method in ('POST','PUT','PATCH','DELETE') and request.headers.get('X-Requested-With')!='XMLHttpRequest': return web.json_response({'error':'درخواست نامعتبر'},status=403)
        return await handler(request)
    app=web.Application(middlewares=[auth],client_max_size=256*1024)
    async def login(req):
        try: data=await req.json()
        except Exception: return web.json_response({'error':'فرمت درخواست نامعتبر است'},status=400)
        supplied=str(data.get('password',''))[:256]
        if not hmac.compare_digest(supplied,password):
            await asyncio.sleep(.7); return web.json_response({'error':'رمز ورود صحیح نیست'},status=401)
        res=web.json_response({'ok':True}); res.set_cookie(COOKIE,token(),httponly=True,secure=secure,samesite='Strict',max_age=28800,path='/'); return res
    async def logout(req):
        r=web.json_response({'ok':True}); r.del_cookie(COOKIE,path='/'); return r
    async def overview(req):
        s=await db.fetchone("SELECT (SELECT COUNT(*) FROM users) users,(SELECT COUNT(*) FROM orders WHERE status='pending') pending,(SELECT COUNT(*) FROM tickets WHERE status IN ('open','answered')) tickets,(SELECT COALESCE(SUM(balance),0) FROM users) balances")
        products=await db.fetchall('SELECT * FROM prices ORDER BY symbol')
        for product in products:
            desc=await db.fetchone('SELECT value FROM settings WHERE key=?',(f"product_{product['symbol']}_description",))
            product['description']=desc['value'] if desc else DEFAULT_DESCRIPTIONS.get(product['symbol'],'')
            product['command']=COMMANDS.get(product['symbol'],'')
        return web.json_response({'stats':s,'products':products,'orders':await db.fetchall('SELECT id,user_id,kind,item,total,status,created_at FROM orders ORDER BY id DESC LIMIT 20'),'layout':await get_layout(db),'buttons':await button_data(db)})
    async def search_users(req):
        query=(req.query.get('q') or '').strip()[:100].lstrip('@')
        try: page=max(1,min(int(req.query.get('page','1')),1_000_000))
        except ValueError: page=1
        page_size=50; offset=(page-1)*page_size
        if query:
            pattern=f'%{query}%'
            where="WHERE CAST(id AS TEXT) LIKE ? OR COALESCE(username,'') LIKE ? COLLATE NOCASE OR full_name LIKE ? COLLATE NOCASE"
            params=(pattern,pattern,pattern)
            total_row=await db.fetchone(f'SELECT COUNT(*) AS total FROM users {where}',params)
            rows=await db.fetchall(f"SELECT id,username,full_name,created_at,kyc_level,balance,blocked FROM users {where} ORDER BY CASE WHEN CAST(id AS TEXT)=? OR username=? COLLATE NOCASE THEN 0 ELSE 1 END,id DESC LIMIT ? OFFSET ?",(*params,query,query,page_size,offset))
        else:
            total_row=await db.fetchone('SELECT COUNT(*) AS total FROM users')
            rows=await db.fetchall('SELECT id,username,full_name,created_at,kyc_level,balance,blocked FROM users ORDER BY id DESC LIMIT ? OFFSET ?',(page_size,offset))
        total=int((total_row or {}).get('total') or 0)
        return web.json_response({'users':rows,'total':total,'page':page,'page_size':page_size,'pages':max(1,(total+page_size-1)//page_size)})
    async def user_detail(req):
        try: user_id=int(req.match_info['user_id'])
        except ValueError: return web.json_response({'error':'شناسه کاربر نامعتبر است'},status=400)
        user=await db.fetchone('SELECT id,username,full_name,created_at,balance,ton_balance,blocked,rules_accepted,phone,kyc_level,bank_cardholder_name,bank_card_last4 FROM users WHERE id=?',(user_id,))
        if not user: return web.json_response({'error':'کاربر پیدا نشد'},status=404)
        orders=await db.fetchall('SELECT id,kind,item,quantity,unit_price,total,status,payment_method,details,created_at,updated_at,reject_reason FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 50',(user_id,))
        kyc=await db.fetchall('SELECT id,status,created_at,reviewed_at,reviewed_by,reason,((photo_file_id IS NOT NULL AND photo_file_id!=\'\') OR (photo_path IS NOT NULL AND photo_path!=\'\')) AS photo_available FROM kyc_requests WHERE user_id=? ORDER BY id DESC LIMIT 20',(user_id,))
        transactions=await db.fetchall('SELECT id,kind,amount,balance_after,reference,reason,created_at FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 50',(user_id,))
        tickets=await db.fetchall('SELECT id,status,created_at,updated_at FROM tickets WHERE user_id=? ORDER BY id DESC LIMIT 30',(user_id,))
        messages=await db.fetchall('SELECT tm.ticket_id,tm.sender_id,tm.body,tm.file_type,tm.created_at FROM ticket_messages tm JOIN tickets t ON t.id=tm.ticket_id WHERE t.user_id=? ORDER BY tm.id DESC LIMIT 50',(user_id,))
        return web.json_response({'user':user,'orders':orders,'kyc':kyc,'transactions':transactions,'tickets':tickets,'ticket_messages':messages})
    async def user_kyc_photo(req):
        try: user_id=int(req.match_info['user_id']); request_id=int(req.match_info['request_id'])
        except ValueError: return web.json_response({'error':'شناسه نامعتبر است'},status=400)
        row=await db.fetchone('SELECT photo_file_id,photo_path FROM kyc_requests WHERE id=? AND user_id=?',(request_id,user_id))
        if not row: return web.json_response({'error':'تصویر برای این درخواست در دسترس نیست'},status=404)
        path=kyc_photo_path(db,request_id)
        if path.is_file() and path.stat().st_size>0:
            return web.FileResponse(path,headers={'Cache-Control':'no-store, private','X-Content-Type-Options':'nosniff'})
        if not row['photo_file_id']: return web.json_response({'error':'تصویر برای این درخواست در دسترس نیست'},status=404)
        bot_token=os.getenv('BOT_TOKEN','').strip()
        if not bot_token: return web.json_response({'error':'دریافت تصویر از تلگرام پیکربندی نشده است'},status=503)
        timeout=aiohttp.ClientTimeout(total=25)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(f'https://api.telegram.org/bot{bot_token}/getFile',params={'file_id':row['photo_file_id']}) as response:
                    result=await response.json(content_type=None)
                    if response.status!=200 or not result.get('ok') or not result.get('result',{}).get('file_path'):
                        return web.json_response({'error':'تلگرام تصویر را در دسترس قرار نداد'},status=502)
                    file_path=result['result']['file_path']
                async with session.get(f'https://api.telegram.org/file/bot{bot_token}/{file_path}') as response:
                    if response.status!=200: return web.json_response({'error':'دریافت تصویر ناموفق بود'},status=502)
                    body=await response.content.read(MAX_KYC_PHOTO_BYTES+1)
                    if len(body)>MAX_KYC_PHOTO_BYTES: return web.json_response({'error':'حجم تصویر بیش از حد مجاز است'},status=413)
                    content_type=response.headers.get('Content-Type','image/jpeg').split(';',1)[0]
                    if not content_type.startswith('image/'): return web.json_response({'error':'فایل دریافتی تصویر نیست'},status=415)
                    stored=store_photo_bytes(db,request_id,body)
                    await db.execute('UPDATE kyc_requests SET photo_path=? WHERE id=?',(str(stored),request_id))
                    return web.Response(body=body,content_type=content_type,headers={'Cache-Control':'no-store, private','X-Content-Type-Options':'nosniff'})
        except Exception:
            return web.json_response({'error':'اتصال امن به تلگرام برای دریافت تصویر ناموفق بود'},status=502)
    async def set_user_blocked(req):
        try: user_id=int(req.match_info['user_id']); data=await req.json()
        except Exception: return web.json_response({'error':'درخواست نامعتبر است'},status=400)
        blocked=data.get('blocked')
        if not isinstance(blocked,bool): return web.json_response({'error':'وضعیت مسدودی نامعتبر است'},status=400)
        user=await db.fetchone('SELECT id FROM users WHERE id=?',(user_id,))
        if not user: return web.json_response({'error':'کاربر پیدا نشد'},status=404)
        await db.execute('UPDATE users SET blocked=? WHERE id=?',(int(blocked),user_id))
        return web.json_response({'ok':True,'blocked':blocked})
    async def adjust_user_balance(req):
        try:
            user_id=int(req.match_info['user_id']); data=await req.json(); delta=float(data.get('delta'))
            reason=str(data.get('reason','')).strip()[:250]
        except (ValueError,TypeError,AttributeError): return web.json_response({'error':'مبلغ یا درخواست نامعتبر است'},status=400)
        if not math.isfinite(delta) or delta==0 or abs(delta)>1_000_000_000_000 or len(reason)<3:
            return web.json_response({'error':'مبلغ باید غیرصفر و دلیل حداقل ۳ نویسه باشد'},status=400)
        if not await db.fetchone('SELECT id FROM users WHERE id=?',(user_id,)): return web.json_response({'error':'کاربر پیدا نشد'},status=404)
        ok=await db.change_balance(user_id,delta,reason)
        if not ok: return web.json_response({'error':'موجودی نامعتبر می‌شود یا تغییر ممکن نیست'},status=409)
        return web.json_response({'ok':True})
    async def button_data(db):
        result=[]
        for key,default in DEFAULTS.items():
            async def val(suffix, fallback):
                row=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{key}_{suffix}',)); return row['value'] if row else fallback
            result.append({'key':key,'label':await val('label',default),'visible':await val('visible','1')!='0','color':await val('color',DEFAULT_COLORS[key]),'emoji':await val('emoji','')})
        return result
    async def save_menu(req):
        data=await req.json(); buttons=data.get('buttons'); layout=data.get('layout')
        if not isinstance(buttons,list) or len(buttons)!=len(DEFAULTS): return web.json_response({'error':'فهرست دکمه‌ها نامعتبر است'},status=400)
        by_key={}
        for item in buttons:
            k=item.get('key'); label=item.get('label')
            if k not in DEFAULTS or k in by_key or not isinstance(label,str) or not label.strip() or len(label)>64 or item.get('color') not in ('default','primary','success','danger') or not isinstance(item.get('visible'),bool): return web.json_response({'error':f'تنظیم دکمه نامعتبر است: {k}'},status=400)
            by_key[k]=item
        seen=[]
        if not isinstance(layout,list) or not layout or any(not isinstance(r,list) or len(r) not in (1,2) for r in layout): return web.json_response({'error':'چیدمان هر ردیف باید یک یا دو دکمه داشته باشد'},status=400)
        for row in layout:
            for k in row:
                if k not in DEFAULTS or k in seen: return web.json_response({'error':'چیدمان دارای دکمه نامعتبر یا تکراری است'},status=400)
                seen.append(k)
        if set(seen)!=set(DEFAULTS): return web.json_response({'error':'همه دکمه‌ها باید در چیدمان باشند'},status=400)
        for k,item in by_key.items():
            for suffix,value in [('label',item['label'].strip()),('visible','1' if item['visible'] else '0'),('color',item['color'])]:
                await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'menu_{k}_{suffix}',value))
        await save_layout(db,layout)
        return web.json_response({'ok':True})
    async def save_product(req):
        data=await req.json(); symbol=data.get('symbol')
        if symbol not in ('TON','TRX','STARS','PREMIUM_3M','PREMIUM_6M','PREMIUM_12M','USD_IRR'): return web.json_response({'error':'محصول نامعتبر است'},status=400)
        try:
            markup=float(data['markup']); fee=float(data['fee']); override=data.get('override')
            override=None if override in ('',None) else float(override)
            buy=bool(data['buy_enabled']); sell=bool(data['sell_enabled'])
            description=data.get('description')
            if description is not None and (not isinstance(description,str) or len(description)>1500): raise ValueError
            if not (0<=markup<=500 and 0<=fee<=500 and (override is None or override>0)): raise ValueError
        except (ValueError,TypeError,KeyError): return web.json_response({'error':'قیمت، درصد یا توضیحات نامعتبر است'},status=400)
        await db.execute('UPDATE prices SET markup=?,fee=?,override=?,buy_enabled=?,sell_enabled=? WHERE symbol=?',(markup,fee,override,int(buy),int(sell),symbol))
        if description is not None:
            old=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'product_{symbol}_description',))
            if not old or old['value']!=description:
                await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(f'product_{symbol}_description',description))
                await db.execute('DELETE FROM settings WHERE key=?',(f'product_{symbol}_entities',))
        return web.json_response({'ok':True})
    async def list_cards(req):
        return web.json_response(await db.fetchall('SELECT id,card_number,holder_name,active,created_at FROM payment_cards ORDER BY active DESC,id DESC'))
    async def add_card(req):
        try: data=await req.json()
        except Exception: return web.json_response({'error':'فرمت درخواست نامعتبر است'},status=400)
        number=re.sub(r'[^0-9]','',str(data.get('card_number','')))
        holder=str(data.get('holder_name','')).strip()
        if not re.fullmatch(r'\d{16}',number) or not 2<=len(holder)<=80: return web.json_response({'error':'شماره کارت باید ۱۶ رقم و نام دارنده معتبر باشد.'},status=400)
        existing=await db.fetchone('SELECT COUNT(*) n FROM payment_cards WHERE card_number=?',(number,))
        if existing and existing['n']: return web.json_response({'error':'این شماره کارت قبلاً ثبت شده است.'},status=409)
        cards=await db.fetchall('SELECT id FROM payment_cards WHERE active=1')
        cur=await db.execute('INSERT INTO payment_cards(card_number,holder_name,active,created_at) VALUES(?,?,?,?)',(number,holder,0 if cards else 1,now()))
        return web.json_response({'ok':True,'id':cur.lastrowid})
    async def activate_card(req):
        card_id=int(req.match_info['card_id'])
        card=await db.fetchone('SELECT id FROM payment_cards WHERE id=?',(card_id,))
        if not card: return web.json_response({'error':'کارت پیدا نشد.'},status=404)
        await db.execute('UPDATE payment_cards SET active=0')
        await db.execute('UPDATE payment_cards SET active=1 WHERE id=?',(card_id,))
        return web.json_response({'ok':True})
    async def delete_card(req):
        card_id=int(req.match_info['card_id']); old=await db.fetchone('SELECT active FROM payment_cards WHERE id=?',(card_id,))
        if not old: return web.json_response({'error':'کارت پیدا نشد.'},status=404)
        await db.execute('DELETE FROM payment_cards WHERE id=?',(card_id,))
        if old['active']:
            next_card=await db.fetchone('SELECT id FROM payment_cards ORDER BY id DESC LIMIT 1')
            if next_card: await db.execute('UPDATE payment_cards SET active=1 WHERE id=?',(next_card['id'],))
        return web.json_response({'ok':True})
    async def get_settings(req):
        rows=await db.fetchall("SELECT key,value FROM settings WHERE key IN ('welcome','rules','payment_info','support_username','support_message','inline_button_style','inline_button_emoji_id','inline_style_rules','inline_style_products','inline_style_payments','inline_style_reviews','inline_style_support','inline_style_admin','inline_style_other')")
        result={r['key']:r['value'] for r in rows}
        result.setdefault('inline_button_style','default')
        result['inline_button_emoji_set']=bool(result.pop('inline_button_emoji_id',None))
        return web.json_response(result)
    async def save_settings(req):
        data=await req.json(); allowed={'welcome','rules','payment_info','support_username','support_message','inline_button_style','inline_style_rules','inline_style_products','inline_style_payments','inline_style_reviews','inline_style_support','inline_style_admin','inline_style_other'}
        clear_emoji=data.pop('clear_inline_button_emoji',False)
        for k,v in data.items():
            if k not in allowed or not isinstance(v,str) or len(v)>4000: return web.json_response({'error':'تنظیم نامعتبر است'},status=400)
        valid_styles=('default','primary','success','danger')
        if 'inline_button_style' in data and data['inline_button_style'] not in valid_styles:
            return web.json_response({'error':'رنگ دکمه نامعتبر است'},status=400)
        if any(k.startswith('inline_style_') and v not in (*valid_styles,'inherit') for k,v in data.items()):
            return web.json_response({'error':'رنگ گروه دکمه نامعتبر است'},status=400)
        for k,v in data.items():
            await db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,v))
            if k in ('welcome','rules','payment_info','support_message'):
                await db.execute('DELETE FROM settings WHERE key=?',(f'{k}_entities',))
        if clear_emoji: await db.execute("DELETE FROM settings WHERE key='inline_button_emoji_id'")
        return web.json_response({'ok':True})
    app.router.add_post('/api/login',login); app.router.add_post('/api/logout',logout); app.router.add_get('/api/overview',overview); app.router.add_get('/api/users',search_users); app.router.add_get('/api/users/{user_id}',user_detail); app.router.add_get('/api/users/{user_id}/kyc/{request_id}/photo',user_kyc_photo); app.router.add_put('/api/users/{user_id}/blocked',set_user_blocked); app.router.add_post('/api/users/{user_id}/balance',adjust_user_balance); app.router.add_put('/api/menu',save_menu); app.router.add_put('/api/product',save_product); app.router.add_get('/api/settings',get_settings); app.router.add_put('/api/settings',save_settings); app.router.add_get('/api/cards',list_cards); app.router.add_post('/api/cards',add_card); app.router.add_put('/api/cards/{card_id}/active',activate_card); app.router.add_delete('/api/cards/{card_id}',delete_card)
    app.router.add_static('/assets/',os.path.join(ROOT,'assets'),show_index=False)
    return app

async def main():
    db=Database(os.getenv('DATABASE_PATH','data/coinvexi.sqlite3')); await db.connect()
    app=create_app(db,None); runner=web.AppRunner(app,access_log=None); await runner.setup()
    host=os.getenv('WEB_ADMIN_HOST','0.0.0.0'); port=int(os.getenv('WEB_ADMIN_PORT','8080'))
    site=web.TCPSite(runner,host,port); await site.start()
    print(f"Owner web console listening on {host}:{port}")
    await asyncio.Event().wait()
if __name__=='__main__': asyncio.run(main())
