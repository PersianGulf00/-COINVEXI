"""Curated Star Gift menu. Prices are Telegram Stars; fulfillment is manual by staff."""
STAR_GIFTS=(
    ('angel_bear','🧸 خرس فرشته',15),
    ('heart_ribbon','💝 قلب روبانی',15),
    ('gift_box','🎁 جعبه هدیه',15),
    ('rose','🌹 رز',25),
    ('birthday_cake','🎂 کیک تولد',50),
    ('bouquet','💐 دسته‌گل',50),
    ('rocket','🚀 موشک',50),
    ('trophy','🏆 جام',100),
    ('ring','💍 انگشتر',100),
    ('diamond','💎 الماس',100),
    ('champagne','🍾 شامپاین',50),
)
GIFT_BY_KEY={key:{'key':key,'name':name,'stars':stars,'item':f'STAR_GIFT_{key.upper()}'} for key,name,stars in STAR_GIFTS}
GIFT_BY_ITEM={gift['item']:gift for gift in GIFT_BY_KEY.values()}
