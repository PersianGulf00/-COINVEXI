"""Telegram Star Gifts catalog. User-defined catalog is stored in settings."""
import json

DEFAULT_STAR_GIFTS=(
    {'key':'angel_bear','name':'🧸 خرس فرشته','stars':15,'item':'STAR_GIFT_ANGEL_BEAR'},
    {'key':'heart_ribbon','name':'💝 قلب روبانی','stars':15,'item':'STAR_GIFT_HEART_RIBBON'},
    {'key':'gift_box','name':'🎁 جعبه هدیه','stars':15,'item':'STAR_GIFT_GIFT_BOX'},
    {'key':'rose','name':'🌹 رز','stars':25,'item':'STAR_GIFT_ROSE'},
    {'key':'birthday_cake','name':'🎂 کیک تولد','stars':50,'item':'STAR_GIFT_BIRTHDAY_CAKE'},
    {'key':'bouquet','name':'💐 دسته‌گل','stars':50,'item':'STAR_GIFT_BOUQUET'},
    {'key':'rocket','name':'🚀 موشک','stars':50,'item':'STAR_GIFT_ROCKET'},
    {'key':'trophy','name':'🏆 جام','stars':100,'item':'STAR_GIFT_TROPHY'},
    {'key':'ring','name':'💍 انگشتر','stars':100,'item':'STAR_GIFT_RING'},
    {'key':'diamond','name':'💎 الماس','stars':100,'item':'STAR_GIFT_DIAMOND'},
    {'key':'champagne','name':'🍾 شامپاین','stars':50,'item':'STAR_GIFT_CHAMPAGNE'},
)

async def load_star_gifts(db):
    row=await db.fetchone("SELECT value FROM settings WHERE key='star_gifts_catalog'")
    if not row or not row['value']:
        return [dict(g) for g in DEFAULT_STAR_GIFTS]
    try:
        gifts=json.loads(row['value'])
        return [g for g in gifts if isinstance(g,dict) and g.get('key') and g.get('item') and g.get('name') and int(g.get('stars',0))>0]
    except (ValueError,TypeError):
        return [dict(g) for g in DEFAULT_STAR_GIFTS]

async def save_star_gifts(db,gifts):
    await db.execute("INSERT INTO settings(key,value) VALUES('star_gifts_catalog',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(gifts,ensure_ascii=False),))
