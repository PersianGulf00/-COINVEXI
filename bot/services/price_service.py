import asyncio, logging
import aiohttp
from bot.database.db import now

log=logging.getLogger(__name__)
IDS={"TON":"the-open-network","TRX":"tron"}
class PriceService:
    def __init__(self, db, url, interval=240): self.db,self.url,self.interval=db,url,interval
    async def refresh(self):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as s:
                async with s.get(self.url,params={"ids":",".join(IDS.values()),"vs_currencies":"usd"}) as r:
                    r.raise_for_status(); data=await r.json()
            for symbol,cid in IDS.items():
                value=float(data[cid]["usd"])
                await self.db.execute("UPDATE prices SET price=?,updated_at=? WHERE symbol=?",(value,now(),symbol))
        except Exception: log.exception("دریافت قیمت ناموفق بود؛ قیمت ذخیره‌شده حفظ شد")
    async def run(self):
        while True:
            await self.refresh(); await asyncio.sleep(self.interval)
