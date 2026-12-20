import json
from bot.filters.menu import DEFAULTS,LAYOUT

async def get_layout(db):
    raw=await db.fetchone("SELECT value FROM settings WHERE key='menu_layout'")
    try: rows=json.loads(raw['value']) if raw else [list(r) for r in LAYOUT]
    except (ValueError,TypeError): rows=[list(r) for r in LAYOUT]
    valid=set(DEFAULTS); seen=set(); cleaned=[]
    for row in rows:
        if not isinstance(row,list): continue
        row=[k for k in row if k in valid and k not in seen][:2]
        seen.update(row)
        if row: cleaned.append(row)
    for key in DEFAULTS:
        if key not in seen: cleaned.append([key])
    return cleaned

async def save_layout(db, rows):
    await db.execute("INSERT INTO settings(key,value) VALUES('menu_layout',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(json.dumps(rows,ensure_ascii=False),))

def place(rows,key,row_index,col):
    rows=[list(r) for r in rows if r]
    for r in rows:
        if key in r: r.remove(key)
    rows=[r for r in rows if r]
    row_index=max(0,min(int(row_index),len(rows)))
    if col not in (0,1): raise ValueError('invalid column')
    if row_index==len(rows): rows.append([])
    target=rows[row_index]
    if len(target)<2:
        target.insert(min(col,len(target)),key)
    else:
        # Preserve displaced button by moving it onto a fresh single-button row.
        displaced=target[col]; target[col]=key; rows.insert(row_index+1,[displaced])
    return [r for r in rows if r]
