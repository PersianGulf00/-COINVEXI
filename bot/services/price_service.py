import asyncio, logging, re
import aiohttp
from bs4 import BeautifulSoup
from bot.database.db import now

log=logging.getLogger(__name__)
NOBITEX_URL="https://apiv2.nobitex.ir/market/stats"
NOBITEX_FALLBACK_URL="https://api.nobitex.ir/market/stats"
COINGECKO_URL="https://api.coingecko.com/api/v3/simple/price"
IDS={"TON":"the-open-network","TRX":"tron"}
FRAGMENT_PAGES={"STARS":"https://fragment.com/stars/buy","PREMIUM_3M":"https://fragment.com/premium/gift","PREMIUM_6M":"https://fragment.com/premium/gift","PREMIUM_12M":"https://fragment.com/premium/gift"}

class PriceService:
    """Iran exchange prices in Rial; official Fragment TON quantities for Stars/Premium."""
    def __init__(self,db,url,interval=240): self.db,self.url,self.interval=db,url,interval
    async def _json(self,session,url,**kwargs):
        async with session.get(url,**kwargs) as response:
            response.raise_for_status(); return await response.json()
    @staticmethod
    def _market_price(stats,*symbols):
        for symbol in symbols:
            item=stats.get(symbol) or {}
            if item and not item.get('isClosed',False):
                value=item.get('latest') or item.get('bestBuy') or item.get('bestSell')
                try:
                    value=float(value)
                    if value>0: return value
                except (ValueError,TypeError): pass
        return None
    @staticmethod
    def _numbers_after(text,label,limit=180):
        pos=text.lower().find(label.lower())
        if pos<0: return []
        chunk=text[pos+len(label):pos+len(label)+limit]
        out=[]
        for match in re.finditer(r'(?<![\w])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*%?',chunk):
            token=match.group(0).strip()
            if token.endswith('%'): continue
            try: out.append(float(token.replace(',','')))
            except ValueError: pass
        return out
    @classmethod
    def parse_fragment_ton(cls,html,symbol):
        text=BeautifulSoup(html,'html.parser').get_text(' ',strip=True)
        if symbol=='STARS':
            vals=cls._numbers_after(text,'50 Stars')
            # Fragment shows USD first and the live TON/GRAM amount second.
            return vals[1]/50 if len(vals)>=2 and vals[1]>0 else None
        label={'PREMIUM_3M':'3 months','PREMIUM_6M':'6 months','PREMIUM_12M':'1 year'}[symbol]
        vals=cls._numbers_after(text,label)
        # Premium page lists the TON amount before the dollar charge (discount percent is skipped).
        return vals[0] if vals and vals[0]>0 else None
    async def _fragment_prices(self,session):
        headers={'User-Agent':'Mozilla/5.0 (compatible; COINVEXISHOP price monitor)'}
        for symbol,url in FRAGMENT_PAGES.items():
            try:
                async with session.get(url,headers=headers) as response:
                    response.raise_for_status(); html=await response.text()
                amount=self.parse_fragment_ton(html,symbol)
                if amount and amount>0:
                    await self.db.execute("UPDATE prices SET base_ton=?,updated_at=? WHERE symbol=?",(amount,now(),symbol))
                else: log.warning('Fragment page parse returned no %s quote; keep cached value',symbol)
            except Exception: log.exception('Fragment quote fetch failed for %s; keep cached value',symbol)
    async def refresh(self):
        timeout=aiohttp.ClientTimeout(total=18)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            stats=None
            for endpoint in (NOBITEX_URL,NOBITEX_FALLBACK_URL):
                try:
                    payload=await self._json(session,endpoint)
                    if payload.get('status')=='ok' and isinstance(payload.get('stats'),dict):
                        stats=payload['stats']; break
                    raise ValueError('Nobitex response has no stats/status ok')
                except Exception: log.warning('Nobitex public price endpoint unavailable: %s',endpoint,exc_info=True)
            usdt_irr=None; ton_irr=None; trx_irr=None; ton_usdt=None
            if stats is not None:
                usdt_irr=self._market_price(stats,'usdt-rls','usdt-irr')
                ton_irr=self._market_price(stats,'ton-rls','ton-irr')
                trx_irr=self._market_price(stats,'trx-rls','trx-irr')
                ton_usdt=self._market_price(stats,'ton-usdt','ton-usd')
                if usdt_irr:
                    fx=await self.db.price('USD_IRR')
                    rate=float(fx['override'] if fx and fx['override'] is not None else usdt_irr)
                    await self.db.execute("UPDATE prices SET price=?,updated_at=? WHERE symbol='USD_IRR'",(rate,now()))
                else:
                    fx=await self.db.price('USD_IRR'); rate=float((fx or {}).get('override') or (fx or {}).get('price') or 0)
                if ton_irr is None and ton_usdt and rate: ton_irr=ton_usdt*rate
                if not trx_irr:
                    trx_usdt=self._market_price(stats,'trx-usdt','trx-usd')
                    if trx_usdt and rate: trx_irr=trx_usdt*rate
                for symbol,value in (("TON",ton_irr),("TRX",trx_irr)):
                    if value and value>0:
                        await self.db.execute("UPDATE prices SET price=?,base_usd=?,updated_at=? WHERE symbol=?",(value,value/rate if rate else 0,now(),symbol))
            else:
                fx=await self.db.price('USD_IRR'); rate=float((fx or {}).get('override') or (fx or {}).get('price') or 0)
                if rate>0:
                    try:
                        data=await self._json(session,self.url,params={'ids':','.join(IDS.values()),'vs_currencies':'usd'})
                        for symbol,cid in IDS.items():
                            value=float(data[cid]['usd'])*rate
                            await self.db.execute("UPDATE prices SET price=?,base_usd=?,updated_at=? WHERE symbol=?",(value,float(data[cid]['usd']),now(),symbol))
                    except Exception: log.exception('Fallback crypto USD quotes failed; keeping last cached exchange prices')
            await self._fragment_prices(session)
            fx=await self.db.price('USD_IRR'); rate=float((fx or {}).get('override') or (fx or {}).get('price') or 0)
            ton=await self.db.price('TON'); ton_rate=float((ton or {}).get('override') or (ton or {}).get('price') or 0)
            if rate>0:
                for symbol in FRAGMENT_PAGES:
                    row=await self.db.price(symbol)
                    # Fragment's displayed TON quantity × the Iranian exchange's current TON/Rial price.
                    if row and row['base_ton']>0 and ton_rate>0:
                        await self.db.execute("UPDATE prices SET price=?,updated_at=? WHERE symbol=?",(float(row['base_ton'])*ton_rate,now(),symbol))
    async def run(self):
        while True:
            try: await self.refresh()
            except asyncio.CancelledError: raise
            except Exception: log.exception('Price update cycle failed; bot continues with last cached prices')
            await asyncio.sleep(self.interval)
