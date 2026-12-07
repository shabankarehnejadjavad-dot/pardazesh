
def main_menu_keyboard():
    return {
        "keyboard": [
            [
                {"text": "➕ ثبت محصول جدید"},
                {"text": "💰 مشاهده قوانین سود"}
            ],
            [
                {"text": "⚙️ تنظیم قوانین سود"},
                {"text": "❌ لغو عملیات"}
            ],
            [
                {"text": "ℹ️ راهنما"}
            ]
        ],
        "resize_keyboard": True,
        "one_time_keyboard": False
    }


def review_keyboard(pending_id):
    return {
        "inline_keyboard": [
            [
                {
                    "text": "تأیید محصول",
                    "callback_data": f"approve:{pending_id}"
                }
            ],
            [
                {
                    "text": "رد محصول",
                    "callback_data": f"reject:{pending_id}"
                }
            ]
        ]
    }
