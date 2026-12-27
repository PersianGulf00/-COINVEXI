import aiosqlite, os, json, logging
from datetime import datetime, timezone

log = logging.getLogger(__name__)
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds")

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT, full_name TEXT NOT NULL, created_at TEXT NOT NULL, balance REAL NOT NULL DEFAULT 0 CHECK(balance>=0), blocked INTEGER NOT NULL DEFAULT 0, rules_accepted INTEGER NOT NULL DEFAULT 0, phone TEXT, kyc_level INTEGER NOT NULL DEFAULT 0, ton_balance REAL NOT NULL DEFAULT 0 CHECK(ton_balance>=0), bank_cardholder_name TEXT, bank_card_last4 TEXT);
CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id), kind TEXT NOT NULL, amount REAL NOT NULL, balance_after REAL NOT NULL, reference TEXT, reason TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS prices(symbol TEXT PRIMARY KEY, price REAL NOT NULL, updated_at TEXT NOT NULL, markup REAL NOT NULL DEFAULT 10, fee REAL NOT NULL DEFAULT 5, override REAL, buy_enabled INTEGER NOT NULL DEFAULT 1, sell_enabled INTEGER NOT NULL DEFAULT 1, base_usd REAL NOT NULL DEFAULT 0, base_ton REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id), kind TEXT NOT NULL, item TEXT NOT NULL, quantity REAL NOT NULL, unit_price REAL NOT NULL, total REAL NOT NULL, status TEXT NOT NULL DEFAULT 'pending', payment_method TEXT, details TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, admin_id INTEGER, reject_reason TEXT, wallet_reserved INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id), status TEXT NOT NULL DEFAULT 'open', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ticket_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, ticket_id INTEGER NOT NULL REFERENCES tickets(id), sender_id INTEGER NOT NULL, body TEXT, file_id TEXT, file_type TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kyc_requests(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL REFERENCES users(id),status TEXT NOT NULL DEFAULT 'pending',created_at TEXT NOT NULL,reviewed_by INTEGER,reviewed_at TEXT,reason TEXT,photo_file_id TEXT,photo_path TEXT);
CREATE TABLE IF NOT EXISTS payment_cards(id INTEGER PRIMARY KEY AUTOINCREMENT,card_number TEXT NOT NULL,holder_name TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS staff_admins(user_id INTEGER PRIMARY KEY,permissions TEXT NOT NULL,added_by INTEGER NOT NULL,created_at TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS idx_kyc_one_pending ON kyc_requests(user_id) WHERE status='pending';
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_tickets_user ON tickets(user_id);
"""

class Database:
    def __init__(self, path): self.path = path
    async def connect(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        async with aiosqlite.connect(self.path) as db:
            await db.executescript(SCHEMA); await db.commit()
            user_columns={r[1] for r in await (await db.execute("PRAGMA table_info(users)")).fetchall()}
            for column,definition in (("rules_accepted","INTEGER NOT NULL DEFAULT 0"),("phone","TEXT"),("kyc_level","INTEGER NOT NULL DEFAULT 0"),("ton_balance","REAL NOT NULL DEFAULT 0 CHECK(ton_balance>=0)"),("bank_cardholder_name","TEXT"),("bank_card_last4","TEXT")):
                if column not in user_columns: await db.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")
            order_columns={r[1] for r in await (await db.execute("PRAGMA table_info(orders)")).fetchall()}
            if 'wallet_reserved' not in order_columns: await db.execute('ALTER TABLE orders ADD COLUMN wallet_reserved INTEGER NOT NULL DEFAULT 0')
            kyc_columns={r[1] for r in await (await db.execute("PRAGMA table_info(kyc_requests)")).fetchall()}
            if 'reason' not in kyc_columns: await db.execute('ALTER TABLE kyc_requests ADD COLUMN reason TEXT')
            if 'photo_file_id' not in kyc_columns: await db.execute('ALTER TABLE kyc_requests ADD COLUMN photo_file_id TEXT')
            if 'photo_path' not in kyc_columns: await db.execute('ALTER TABLE kyc_requests ADD COLUMN photo_path TEXT')
            await db.commit()
            columns={r[1] for r in await (await db.execute("PRAGMA table_info(prices)")).fetchall()}
            if "base_usd" not in columns:
                await db.execute("ALTER TABLE prices ADD COLUMN base_usd REAL NOT NULL DEFAULT 0")
                await db.execute("UPDATE prices SET base_usd=price WHERE symbol!='USD_IRR'")
            if "base_ton" not in columns:
                await db.execute("ALTER TABLE prices ADD COLUMN base_ton REAL NOT NULL DEFAULT 0")
            seed=(("TON",0.0,0.0),("TRX",0.0,0.0),("STARS",0.02,0.019964),("PREMIUM_3M",12.0,15.95),("PREMIUM_6M",15.99,21.28),("PREMIUM_12M",28.99,38.58),("USD_IRR",0.0,0.0))
            for symbol, price, ton in seed:
                await db.execute("INSERT OR IGNORE INTO prices(symbol,price,base_usd,base_ton,updated_at) VALUES(?,?,?,?,?)",(symbol,price,price,ton,now()))
            # Correct the old erroneous built-in USD estimates once, without overwriting admin overrides.
            migrated=await (await db.execute("SELECT value FROM settings WHERE key='fragment_ton_seed_v1'")).fetchone()
            if not migrated:
                for symbol,usd,ton in (("STARS",0.015,0.019964),("PREMIUM_3M",11.99,15.95),("PREMIUM_6M",15.99,21.28),("PREMIUM_12M",28.99,38.58)):
                    await db.execute("UPDATE prices SET base_usd=?,base_ton=? WHERE symbol=?",(usd,ton,symbol))
                await db.execute("INSERT INTO settings(key,value) VALUES('fragment_ton_seed_v1','1')")
            await db.commit()
    async def execute(self, sql, params=()):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row
            cur=await db.execute(sql,params); await db.commit(); return cur
    async def fetchone(self, sql, params=()):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row
            cur=await db.execute(sql,params); row=await cur.fetchone(); return dict(row) if row else None
    async def fetchall(self, sql, params=()):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row
            cur=await db.execute(sql,params); return [dict(x) for x in await cur.fetchall()]
    async def create_kyc_request(self, user_id):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("BEGIN IMMEDIATE")
            pending=await (await db.execute("SELECT id FROM kyc_requests WHERE user_id=? AND status='pending'",(user_id,))).fetchone()
            if pending: await db.rollback(); return None
            cur=await db.execute("INSERT INTO kyc_requests(user_id,status,created_at) VALUES(?,'pending',?)",(user_id,now()))
            await db.commit(); return cur.lastrowid
    async def review_kyc_request(self, request_id, admin_id, approved, reason=''):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row; await db.execute("BEGIN IMMEDIATE")
            row=await (await db.execute("SELECT * FROM kyc_requests WHERE id=? AND status='pending'",(request_id,))).fetchone()
            if not row: await db.rollback(); return None
            status='approved' if approved else 'rejected'
            await db.execute("UPDATE kyc_requests SET status=?,reviewed_by=?,reviewed_at=?,reason=? WHERE id=? AND status='pending'",(status,admin_id,now(),reason,request_id))
            if approved: await db.execute("UPDATE users SET kyc_level=2 WHERE id=?",(row['user_id'],))
            await db.commit(); return dict(row)
    async def register_user(self, user):
        await self.execute("INSERT INTO users(id,username,full_name,created_at) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET username=excluded.username,full_name=excluded.full_name", (user.id,user.username,user.full_name or "",now()))
    async def request_ton_withdrawal(self, uid, amount, address):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row; await db.execute('BEGIN IMMEDIATE')
            user=await (await db.execute('SELECT ton_balance,kyc_level FROM users WHERE id=?',(uid,))).fetchone()
            if not user or user['kyc_level']<2: await db.rollback(); return 'kyc'
            if amount<=0 or user['ton_balance']<amount: await db.rollback(); return 'balance'
            await db.execute('UPDATE users SET ton_balance=ton_balance-? WHERE id=?',(amount,uid))
            cur=await db.execute("INSERT INTO orders(user_id,kind,item,quantity,unit_price,total,payment_method,details,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(uid,'crypto_withdrawal','TON',amount,1,amount,'manual',address,now(),now()))
            await db.commit(); return cur.lastrowid
    async def review_crypto_order(self, order_id, admin_id, approved, reason=''):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row; await db.execute('BEGIN IMMEDIATE')
            row=await (await db.execute("SELECT * FROM orders WHERE id=? AND kind IN ('crypto_deposit','crypto_withdrawal') AND status='pending'",(order_id,))).fetchone()
            if not row: await db.rollback(); return None
            if row['kind']=='crypto_deposit' and approved:
                await db.execute('UPDATE users SET ton_balance=ton_balance+? WHERE id=?',(row['quantity'],row['user_id']))
            elif row['kind']=='crypto_withdrawal' and not approved:
                await db.execute('UPDATE users SET ton_balance=ton_balance+? WHERE id=?',(row['quantity'],row['user_id']))
            await db.execute('UPDATE orders SET status=?,admin_id=?,reject_reason=?,updated_at=? WHERE id=?',('approved' if approved else 'rejected',admin_id,reason,now(),order_id))
            await db.commit(); return dict(row)
    async def request_withdrawal(self, uid, amount, sheba):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row; await db.execute("BEGIN IMMEDIATE")
            user=await (await db.execute("SELECT balance,kyc_level FROM users WHERE id=?",(uid,))).fetchone()
            if not user or user['kyc_level']<2: await db.rollback(); return 'kyc'
            if amount<=0 or user['balance']<amount: await db.rollback(); return 'balance'
            balance=user['balance']-amount
            await db.execute("UPDATE users SET balance=? WHERE id=?",(balance,uid))
            cur=await db.execute("INSERT INTO orders(user_id,kind,item,quantity,unit_price,total,payment_method,details,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(uid,'withdrawal','bank_transfer',1,amount,amount,'manual',sheba,now(),now()))
            oid=cur.lastrowid
            await db.execute("INSERT INTO transactions(user_id,kind,amount,balance_after,reference,reason,created_at) VALUES(?,?,?,?,?,?,?)",(uid,'withdrawal_hold',-amount,balance,str(oid),'رزرو درخواست برداشت تا بررسی ادمین',now()))
            await db.commit(); return oid
    async def review_withdrawal(self, order_id, admin_id, approved, reason=''):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row; await db.execute("BEGIN IMMEDIATE")
            row=await (await db.execute("SELECT * FROM orders WHERE id=? AND kind='withdrawal' AND status='pending'",(order_id,))).fetchone()
            if not row: await db.rollback(); return None
            if not approved:
                user=await (await db.execute("SELECT balance FROM users WHERE id=?",(row['user_id'],))).fetchone()
                balance=user['balance']+row['total']
                await db.execute("UPDATE users SET balance=? WHERE id=?",(balance,row['user_id']))
                await db.execute("INSERT INTO transactions(user_id,kind,amount,balance_after,reference,reason,created_at) VALUES(?,?,?,?,?,?,?)",(row['user_id'],'withdrawal_release',row['total'],balance,str(order_id),reason or 'آزادسازی مبلغ درخواست ردشده',now()))
            await db.execute("UPDATE orders SET status=?,admin_id=?,reject_reason=?,updated_at=? WHERE id=?",('approved' if approved else 'rejected',admin_id,reason,now(),order_id))
            await db.commit(); return dict(row)
    async def create_order(self, uid, kind, item, qty, unit, total, method, details=""):
        cur=await self.execute("INSERT INTO orders(user_id,kind,item,quantity,unit_price,total,payment_method,details,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)", (uid,kind,item,qty,unit,total,method,details,now(),now())); return cur.lastrowid
    async def create_wallet_purchase(self, uid, item, qty, unit, total, details='پرداخت از کیف پول'):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row
            await db.execute('BEGIN IMMEDIATE')
            user=await (await db.execute('SELECT balance,kyc_level FROM users WHERE id=?',(uid,))).fetchone()
            if not user or int(user['kyc_level'] or 0)<2:
                await db.rollback(); return 'kyc'
            if float(user['balance'] or 0)<float(total):
                await db.rollback(); return 'balance'
            balance=float(user['balance'])-float(total)
            await db.execute('UPDATE users SET balance=? WHERE id=?',(balance,uid))
            cur=await db.execute("INSERT INTO orders(user_id,kind,item,quantity,unit_price,total,payment_method,details,created_at,updated_at,wallet_reserved) VALUES(?,?,?,?,?,?,?,?,?,?,1)",(uid,'purchase',item,qty,unit,total,'wallet',details,now(),now()))
            oid=cur.lastrowid
            await db.execute('INSERT INTO transactions(user_id,kind,amount,balance_after,reference,reason,created_at) VALUES(?,?,?,?,?,?,?)',(uid,'purchase',-float(total),balance,str(oid),item,now()))
            await db.commit(); return oid
    async def settle_wallet_order(self, order_id, admin_id, approved, reason=""):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row; await db.execute("BEGIN IMMEDIATE")
            row=await (await db.execute("SELECT * FROM orders WHERE id=?",(order_id,))).fetchone()
            if not row or row["status"]!="pending": await db.rollback(); return None
            if row["payment_method"]=="wallet" and approved and not row['wallet_reserved']:
                u=await (await db.execute("SELECT balance FROM users WHERE id=?",(row["user_id"],))).fetchone()
                if not u or u["balance"] < row["total"]: await db.rollback(); return "insufficient"
                balance=u["balance"]-row["total"]
                await db.execute("UPDATE users SET balance=? WHERE id=?",(balance,row["user_id"]))
                await db.execute("INSERT INTO transactions(user_id,kind,amount,balance_after,reference,reason,created_at) VALUES(?,?,?,?,?,?,?)",(row["user_id"],"purchase",-row["total"],balance,str(order_id),row["item"],now()))
            if row['payment_method']=='wallet' and not approved and row['wallet_reserved']:
                u=await (await db.execute("SELECT balance FROM users WHERE id=?",(row["user_id"],))).fetchone()
                balance=float(u['balance'] if u else 0)+float(row['total'])
                await db.execute("UPDATE users SET balance=? WHERE id=?",(balance,row["user_id"]))
                await db.execute("INSERT INTO transactions(user_id,kind,amount,balance_after,reference,reason,created_at) VALUES(?,?,?,?,?,?,?)",(row["user_id"],"purchase_refund",row["total"],balance,str(order_id),reason or 'بازگشت مبلغ سفارش کیف پول ردشده',now()))
            await db.execute("UPDATE orders SET status=?,admin_id=?,reject_reason=?,updated_at=? WHERE id=?",("approved" if approved else "rejected",admin_id,reason,now(),order_id)); await db.commit(); return dict(row)
    async def decide_topup(self, order_id, admin_id, approved, reason=""):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory=aiosqlite.Row; await db.execute("BEGIN IMMEDIATE")
            row=await (await db.execute("SELECT * FROM orders WHERE id=?",(order_id,))).fetchone()
            if not row or row["status"]!="pending": await db.rollback(); return None
            if approved:
                u=await (await db.execute("SELECT balance FROM users WHERE id=?",(row["user_id"],))).fetchone(); balance=u["balance"]+row["total"]
                await db.execute("UPDATE users SET balance=? WHERE id=?",(balance,row["user_id"]))
                await db.execute("INSERT INTO transactions(user_id,kind,amount,balance_after,reference,reason,created_at) VALUES(?,?,?,?,?,?,?)",(row["user_id"],"topup",row["total"],balance,str(order_id),"شارژ تاییدشده",now()))
            await db.execute("UPDATE orders SET status=?,admin_id=?,reject_reason=?,updated_at=? WHERE id=?",("approved" if approved else "rejected",admin_id,reason,now(),order_id)); await db.commit(); return dict(row)
    async def change_balance(self, uid, delta, reason):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("BEGIN IMMEDIATE"); row=await (await db.execute("SELECT balance FROM users WHERE id=?",(uid,))).fetchone()
            if not row: await db.rollback(); return False
            balance=row[0]+delta
            if balance < 0: await db.rollback(); return False
            await db.execute("UPDATE users SET balance=? WHERE id=?",(balance,uid))
            await db.execute("INSERT INTO transactions(user_id,kind,amount,balance_after,reason,created_at) VALUES(?,?,?,?,?,?)",(uid,"admin_adjustment",delta,balance,reason,now())); await db.commit(); return True
    async def update_price(self, symbol, price=None, markup=None, fee=None, override=None, enabled=None):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("INSERT OR IGNORE INTO prices(symbol,price,updated_at) VALUES(?,?,?)",(symbol,price or 0,now()))
            for col,val in (("price",price),("markup",markup),("fee",fee),("override",override),("buy_enabled",enabled),("sell_enabled",enabled)):
                if val is not None: await db.execute(f"UPDATE prices SET {col}=?,updated_at=? WHERE symbol=?",(val,now(),symbol))
            await db.commit()
    async def price(self,symbol): return await self.fetchone("SELECT * FROM prices WHERE symbol=?",(symbol,))
