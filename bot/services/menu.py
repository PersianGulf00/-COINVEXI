import logging
from aiogram.exceptions import TelegramBadRequest
from bot.keyboards.common import menu
log=logging.getLogger(__name__)
async def send_menu(message,text,db):
    try:
        await message.answer(text,reply_markup=await menu(db)); return True
    except TelegramBadRequest:
        log.exception('Telegram rejected custom-emoji button icon; sending standard keyboard')
        await message.answer(text,reply_markup=await menu(db,include_custom_emoji=False)); return False
