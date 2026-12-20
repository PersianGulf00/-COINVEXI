from aiogram.filters import BaseFilter

# These labels mirror the user's reference menu. They are genuine persistent
# ReplyKeyboard buttons, shown in the lower keyboard area (not in chat messages).
DEFAULTS={
 'services':'خدمات مجازی 🛒',
 'mediator':'درخواست واسطه ✓',
 'number':'شماره مجازی ⚡',
 'ton_gram':'تون - گرام 💎',
 'premium':'پرمیوم 🎖',
 'stars':'استارز ⭐',
 'star_gift':'گیفت استارزی ♡',
 'star_action':'دی اکشن استارزی 💞',
 'account':'حساب کاربری 👤',
 'support':'پشتیبانی + تیکت 📞',
 'wallet':'کیف پول + شارژ ▣',
 'points':'امتیاز گیری ♙',
 'miniapp':'مینی اپ ▣',
 'nft':'مارکت NFT ⠿',
 'sell_ton':'فروش تون به ما + تسویه آنی کارتی 🔥',
}
DEFAULT_COLORS={
 'services':'danger','mediator':'success','number':'success','ton_gram':'primary',
 'premium':'danger','stars':'danger','star_gift':'success','star_action':'success',
 'account':'primary','support':'danger','wallet':'danger','points':'success',
 'miniapp':'primary','nft':'primary','sell_ton':'danger',
}
LAYOUT=(
 ('services',),
 ('mediator','number'),
 ('ton_gram',),
 ('premium','stars'),
 ('star_gift','star_action'),
 ('account',),
 ('support','wallet'),
 ('points',),
 ('miniapp','nft'),
 ('sell_ton',),
)
class MenuButton(BaseFilter):
    def __init__(self,key): self.key=key
    async def __call__(self,message,db):
        if not message.text: return False
        row=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{self.key}_visible',))
        if row and row['value']=='0': return False
        row=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{self.key}_label',))
        return message.text==(row['value'] if row and row['value'] else DEFAULTS[self.key])
