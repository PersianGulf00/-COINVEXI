from aiogram.filters import BaseFilter

DEFAULTS={
 'buy':'🛍 خرید','sell':'💱 فروش ارز','wallet':'👛 کیف پول',
 'support':'🎫 پشتیبانی','prices':'📈 قیمت لحظه‌ای','help':'📜 راهنما'}
class MenuButton(BaseFilter):
    def __init__(self,key): self.key=key
    async def __call__(self,message,db):
        if not message.text: return False
        row=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{self.key}_visible',))
        if row and row['value']=='0': return False
        row=await db.fetchone('SELECT value FROM settings WHERE key=?',(f'menu_{self.key}_label',))
        return message.text==(row['value'] if row else DEFAULTS[self.key])
