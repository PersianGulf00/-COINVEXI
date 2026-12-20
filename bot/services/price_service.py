import asyncio, logging, re
import aiohttp
from bs4 import BeautifulSoup
from bot.database.db import now

log=logging.getLogger(__name__)
TABDEAL_URL="https://api-web.tabdeal.org/r/plots/currencies/dynamic-info/"
NOBITEX_URL="https://apiv2.nobitex.ir/market/stats"
NOBITEX_FALLBACK_URL="https://api.nobitex.ir/market/stats"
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
    async def _tabdeal_quotes(self,session):
        """Tabdeal public display feed reports IRT prices in toman; convert to rial (×10)."""
        data=await self._json(session,TABDEAL_URL)
        currencies=data.get('currencies') if isinstance(data,dict) else None
        if not isinstance(currencies,dict): raise ValueError('Tabdeal response missing currencies map')
        def quote(asset,quote):
            pair=currencies.get(asset,{}).get(quote,{})
            try:
                value=float(pair.get('price'))
                return value if value>0 else None
            except (AttributeError,TypeError,ValueError): return None
        usdt_toman=quote('USDT','IRT')
        usdt_irr=usdt_toman*10 if usdt_toman else None
        result={}
        for symbol in ('TON','TRX'):
            toman=quote(symbol,'IRT') or (quote('TONCOIN','IRT') if symbol=='TON' else None)
            if toman: result[symbol]=toman*10
            else:
                tether=quote(symbol,'USDT') or (quote('TONCOIN','USDT') if symbol=='TON' else None)
                if tether and usdt_irr: result[symbol]=tether*usdt_irr
        return usdt_irr,result
    async def _nobitex_quotes(self,session):
        stats=None
        for endpoint in (NOBITEX_URL,NOBITEX_FALLBACK_URL):
            try:
                payload=await self._json(session,endpoint)
                if payload.get('status')=='ok' and isinstance(payload.get('stats'),dict):
                    stats=payload['stats']; break
                raise ValueError('Nobitex response missing stats')
            except Exception: log.warning('Nobitex fallback unavailable: %s',endpoint,exc_info=True)
        if not stats: return None,{}
        return self._market_price(stats,'usdt-rls','usdt-irr'),{
            'TON':self._market_price(stats,'ton-rls','ton-irr'),
            'TRX':self._market_price(stats,'trx-rls','trx-irr')}
    async def refresh(self):
        timeout=aiohttp.ClientTimeout(total=18)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            source='Tabdeal'
            try: usdt_irr,quotes=await self._tabdeal_quotes(session)
            except Exception:
                log.exception('Tabdeal public market feed failed; trying Nobitex fallback')
                source='Nobitex fallback'
                usdt_irr,quotes=await self._nobitex_quotes(session)
            fx=await self.db.price('USD_IRR')
            if usdt_irr and usdt_irr>0:
                # USD_IRR is kept as a compatibility key, but contains the local USDT/IRR market quote.
                rate=float(fx['override'] if fx and fx['override'] is not None else usdt_irr)
                await self.db.execute("UPDATE prices SET price=?,updated_at=? WHERE symbol='USD_IRR'",(rate,now()))
                await self.db.execute("INSERT INTO settings(key,value) VALUES('live_price_source',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(source,))
            else:
                rate=float((fx or {}).get('override') or (fx or {}).get('price') or 0)
            for symbol in ('TON','TRX'):
                value=quotes.get(symbol)
                if not value and rate>0:
                    # If the Iranian venue omits that pair, use a public USD quote against its local USDT rate.
                    try:
                        data=await self._json(session,self.url,params={'ids':IDS[symbol],'vs_currencies':'usd'})
                        usd=float(data[IDS[symbol]]['usd'])
                        value=usd*rate
                    except Exception: log.warning('No local %s quote or USD fallback; retaining cached price',symbol,exc_info=True)
                if value and value>0:
                    await self.db.execute("UPDATE prices SET price=?,base_usd=?,updated_at=? WHERE symbol=?",(value,value/rate if rate else 0,now(),symbol))
            await self._fragment_prices(session)
            ton=await self.db.price('TON')
            ton_rate=float((ton or {}).get('override') if ton and ton.get('override') is not None else (ton or {}).get('price') or 0)
            if ton_rate>0:
                for symbol in FRAGMENT_PAGES:
                    row=await self.db.price(symbol)
                    if row and row['base_ton']>0:
                        await self.db.execute("UPDATE prices SET price=?,updated_at=? WHERE symbol=?",(float(row['base_ton'])*ton_rate,now(),symbol))
    async def run(self):
        while True:
            try: await self.refresh()
            except asyncio.CancelledError: raise
            except Exception: log.exception('Price update cycle failed; bot continues with last cached prices')
            await asyncio.sleep(self.interval)
