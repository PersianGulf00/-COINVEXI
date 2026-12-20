from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

class BlockedUserMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: dict):
        user = getattr(event, 'from_user', None)
        db = data.get('db')
        if user and db:
            row = await db.fetchone('SELECT blocked FROM users WHERE id=?', (user.id,))
            if row and row['blocked']:
                answer = getattr(event, 'answer', None)
                if answer:
                    try: await answer('دسترسی حساب شما مسدود شده است.')
                    except Exception: pass
                return None
        return await handler(event, data)
