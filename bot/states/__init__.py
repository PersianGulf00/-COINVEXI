from aiogram.fsm.state import State, StatesGroup
class Flow(StatesGroup):
    quantity=State(); details=State(); topup=State(); topup_receipt=State(); sell_quantity=State(); sell_info=State(); ticket=State(); admin_reply=State(); admin_reject=State(); admin_input=State(); admin_emoji=State()
