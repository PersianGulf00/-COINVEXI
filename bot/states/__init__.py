from aiogram.fsm.state import State, StatesGroup
class Flow(StatesGroup):
    quantity=State(); details=State(); topup=State(); topup_receipt=State(); sell_quantity=State(); sell_info=State(); ticket=State(); admin_reply=State(); admin_reject=State(); admin_input=State(); kyc_photo=State(); withdraw_amount=State(); withdraw_sheba=State(); order_username=State(); order_receipt=State(); premium_recipient=State(); premium_target_id=State(); admin_product_description=State(); mediator_counterparty=State(); mediator_details=State()
