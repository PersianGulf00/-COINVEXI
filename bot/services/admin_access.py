import json

PERMISSIONS={
    'tickets':'تیکت‌ها',
    'kyc':'احراز سطح ۲',
    'orders':'سفارش‌ها و فروش',
    'wallet':'شارژ و برداشت',
    'users':'کاربران و موجودی',
    'catalog':'محصولات و قیمت‌ها',
    'settings':'تنظیمات ربات و منو',
    'broadcast':'پیام همگانی',
}

async def staff_permissions(db,user_id):
    row=await db.fetchone('SELECT permissions FROM staff_admins WHERE user_id=?',(user_id,))
    if not row: return set()
    try: return set(json.loads(row['permissions'] or '[]'))
    except (ValueError,TypeError): return set()

async def is_allowed(user_id,config,db,permission='all'):
    if user_id in config.admin_ids: return True
    permissions=await staff_permissions(db,user_id)
    if 'all' in permissions: return True
    if permission=='home': return bool(permissions)
    return permission in permissions

async def recipients(db,config,permission='all'):
    rows=await db.fetchall('SELECT user_id,permissions FROM staff_admins')
    result=set(config.admin_ids)
    registered={row['id'] for row in await db.fetchall('SELECT id FROM users')}
    for row in rows:
        if row['user_id'] not in registered: continue
        try: permissions=set(json.loads(row['permissions'] or '[]'))
        except (ValueError,TypeError): permissions=set()
        if 'all' in permissions or permission in permissions:
            result.add(row['user_id'])
    return sorted(result)
