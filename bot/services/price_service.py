import asyncio, logging
import aiohttp
from bot.database.db import now

log=logging.getLogger(__name__)
IDS={"TON":"the-open-network","TRX":"tron"}
FIXED=("STARS","PREMIUM_3M","PREMIUM_6M","PREMIUM_12M")
FX_URL="https://open.er-api.com/v6/latest/USD"
class PriceService:
    """Fetch crypto USD quotes and USD/IRR FX; store all customer-facing prices in rials."""
    def __init__(self,db,url,interval=240): self.db,self.url,self.interval=db,url,interval
    async def _get_json(self,session,url,params=None):
        async with session.get(url,params=params) as resp:
            resp.raise_for_status(); return await resp.json()
    async def refresh(self):
        timeout=aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            try:
                fx_payload=await self._get_json(session,FX_URL)
                if fx_payload.get("result")!="success": raise ValueError("FX provider returned failure")
                usd_irr=float(fx_payload["rates"]["IRR"])
                if usd_irr<=0: raise ValueError("invalid USD/IRR rate")
                fx_override=await self.db.price("USD_IRR")
                usd_irr=float(fx_override["override"] or usd_irr) if fx_override else usd_irr
                await self.db.execute("UPDATE prices SET price=?,updated_at=? WHERE symbol='USD_IRR'",(usd_irr,now()))
            except Exception:
                log.exception("USD/IRR fetch failed; falling back to last cached FX")
                fxrow=await self.db.price("USD_IRR")
                usd_irr=float((fxrow or {}).get("override") or (fxrow or {}).get("price") or 0)
            try:
                payload=await self._get_json(session,self.url,{"ids":",".join(IDS.values()),"vs_currencies":"usd"})
                crypto={symbol:float(payload[cid]["usd"]) for symbol,cid in IDS.items()}
                if not all(value>0 for value in crypto.values()): raise ValueError("invalid crypto quote")
                for symbol,value in crypto.items():
                    await self.db.execute("UPDATE prices SET base_usd=?,price=?,updated_at=? WHERE symbol=?",(value,value*usd_irr,now(),symbol))
            except Exception:
                log.exception("Crypto price fetch failed; preserving cached prices")
            if usd_irr>0:
                for symbol in FIXED:
                    row=await self.db.price(symbol)
                    if row and row["base_usd"]>0:
                        await self.db.execute("UPDATE prices SET price=?,updated_at=? WHERE symbol=?",(float(row["base_usd"])*usd_irr,now(),symbol))
    async def run(self):
        while True:
            try: await self.refresh()
            except asyncio.CancelledError: raise
            except Exception: log.exception("Price update cycle failed; bot continues with cached rates")
            await asyncio.sleep(self.interval)
