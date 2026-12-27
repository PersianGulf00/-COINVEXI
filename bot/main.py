import asyncio, logging
from aiogram import Bot,Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage
from bot.config import load_config
from bot.database import Database
from bot.services.price_service import PriceService
from bot.middlewares import BlockedUserMiddleware,KycGateMiddleware,InlineButtonThemeMiddleware
from bot.handlers import user,wallet,orders,sell_crypto,tickets,admin,admin_reject,admin_panel,kyc

logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(name)s: %(message)s")
async def main():
    cfg=load_config(); db=Database(cfg.database_path); await db.connect()
    bot=Bot(cfg.bot_token,default=DefaultBotProperties())
    bot.session.middleware.register(InlineButtonThemeMiddleware(db))
    dp=Dispatcher(storage=MemoryStorage()); dp["db"]=db; dp["config"]=cfg
    dp.message.middleware(BlockedUserMiddleware()); dp.callback_query.middleware(BlockedUserMiddleware())
    dp.message.middleware(KycGateMiddleware()); dp.callback_query.middleware(KycGateMiddleware())
    for router in (kyc.router,user.router,wallet.router,orders.router,sell_crypto.router,tickets.router,admin_panel.router,admin.router,admin_reject.router): dp.include_router(router)
    price=PriceService(db,cfg.price_api_url,cfg.price_interval); task=asyncio.create_task(price.run(),name="price-service")
    try: await dp.start_polling(bot,allowed_updates=dp.resolve_used_update_types())
    finally:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass
        await bot.session.close()
if __name__=="__main__": asyncio.run(main())
