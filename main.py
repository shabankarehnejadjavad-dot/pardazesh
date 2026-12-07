
import logging
import time

from processor_bot import config
from processor_bot.bale_api import BaleAPI
from processor_bot.receiver import extract_message_content
from processor_bot.keyboards import review_keyboard, main_menu_keyboard

from processor_bot.parser import parse_product
from processor_bot.pricing import (
    calculate_price,
    save_rules,
    format_price
)

from processor_bot.product_manager import (
    approve_pending,
    reject_pending,
    finish_product
)

from shared import database
from processor_bot.profit_rules_ui import open_profit_menu, handle_profit_message, handle_profit_callback


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

log = logging.getLogger("GamStyleProcessor")


api = BaleAPI(config.BOT_TOKEN)


# کاربران در انتظار ارسال قوانین سود از طریق منوی تنظیمات
awaiting_rules = set()


def send(chat_id, text, keyboard=None):

    api.send(
        chat_id,
        text,
        keyboard
    )


def get_user_id(message):

    user = message.get("from") or {}

    try:
        return int(user.get("id", 0))
    except (TypeError, ValueError):
        return 0


def is_admin(user_id):

    return int(user_id) == config.ADMIN_ID


def show_rules(chat_id):

    rules = database.get_profit_rules()

    if not rules:

        send(
            chat_id,
            "هنوز قانون سودی ثبت نشده است.\n\n"
            "برای تنظیم قوانین، دکمه «⚙️ تنظیم قوانین سود» را انتخاب کن."
        )

        return

    lines = ["قوانین فعلی سود:\n"]

    for rule in rules:

        maximum = (
            format_price(rule["maximum"])
            if rule["maximum"] is not None
            else "بدون سقف"
        )

        lines.append(
            f"{format_price(rule['minimum'])} تا {maximum}"
            f" تومان ← سود {format_price(rule['profit'])} تومان"
        )

    send(
        chat_id,
        "\n".join(lines),
        main_menu_keyboard()
    )


def handle_set_rules(chat_id, text):

    content = text.split(
        "\n",
        1
    )

    if len(content) < 2:

        send(
            chat_id,
            "قالب تنظیم سود:\n\n"
            "0-1399999:200000\n"
            "1400000-2499999:350000\n"
            "2500000-*:500000\n\n"
            "مبالغ به تومان هستند."
        )

        return

    try:

        rules = save_rules(
            content[1]
        )

        send(
            chat_id,
            f"قوانین سود با موفقیت ذخیره شدند.\n"
            f"تعداد بازه‌ها: {len(rules)}",
            main_menu_keyboard()
        )

    except Exception as exc:

        send(
            chat_id,
            f"خطا در تنظیم قوانین:\n{exc}",
            main_menu_keyboard()
        )


def show_product_preview(chat_id, product, image_file_id, pending_id):

    caption = (
        "محصول جدید دریافت شد.\n\n"
        f"شناسه تأمین‌کننده: #{product['supplier_id']}\n"
        f"نام: {product['title']}\n"
        f"نوع: {product['variant_title']}\n"
        f"قیمت خرید: {format_price(product['purchase_price'])} تومان\n"
        f"سود: {format_price(product['profit'])} تومان\n"
        f"قیمت فروش: {format_price(product['sale_price'])} تومان\n"
        f"دسته: {product['category']}\n\n"
        "برای ثبت محصول، آن را تأیید کن."
    )

    api.send_photo(
        chat_id,
        image_file_id,
        caption,
        review_keyboard(pending_id)
    )


def handle_new_product(message, chat_id):

    content = extract_message_content(
        message
    )

    if not content["image_file_id"]:

        send(
            chat_id,
            "تصویر محصول پیدا نشد.\n"
            "لطفاً پست را همراه تصویر برای ربات بفرست."
        )

        return

    if not content["text"].strip():

        send(
            chat_id,
            "متن محصول پیدا نشد."
        )

        return

    try:

        product = parse_product(
            content["text"]
        )

        duplicate = database.is_duplicate(
            product["supplier_id"]
        )

        if duplicate["duplicate"]:

            old_code = duplicate["internal_code"]

            send(
                chat_id,
                "این شناسه قبلاً دریافت شده است.\n"
                + (
                    f"کد داخلی قبلی: {old_code}"
                    if old_code else ""
                )
            )

            return

        price_data = calculate_price(
            product["purchase_price"]
        )

        product.update(price_data)

        pending_id = database.create_pending(
            product,
            content["image_file_id"],
            price_data
        )

        show_product_preview(
            chat_id,
            product,
            content["image_file_id"],
            pending_id
        )

    except Exception as exc:

        log.exception("Product processing failed")

        send(
            chat_id,
            f"محصول پردازش نشد:\n{exc}"
        )


def handle_stock_message(user_id, chat_id, text):

    state = database.get_state(
        user_id
    )

    if not state:
        return False

    if state["state"] != "awaiting_stock":
        return False

    normalized = text.translate(
        str.maketrans(
            "۰۱۲۳۴۵۶۷۸۹",
            "0123456789"
        )
    )

    if not normalized.isdigit():

        send(
            chat_id,
            "موجودی باید یک عدد صحیح باشد.\n"
            "مثلاً: 12"
        )

        return True

    stock = int(normalized)

    if stock <= 0:

        send(
            chat_id,
            "برای ثبت محصول قابل فروش، موجودی باید بیشتر از صفر باشد."
        )

        return True

    try:

        result = finish_product(
            state["pending_id"],
            stock
        )

        database.clear_state(user_id)

        send(
            chat_id,
            "محصول با موفقیت در فروشگاه ذخیره شد.\n\n"
            f"نام: {result['title']}\n"
            f"شناسه داخلی: {result['internal_code']}\n"
            f"شناسه پایگاه داده: {result['product_id']}\n"
            f"قیمت خرید: {format_price(result['purchase_price'])} تومان\n"
            f"قیمت فروش: {format_price(result['sale_price'])} تومان\n"
            f"سود: {format_price(result['profit'])} تومان\n"
            f"موجودی: {result['stock']}\n\n"
            "اکنون می‌توانی از پنل مدیریت ربات فروشگاهی، محصول را منتشر کنی.",
            main_menu_keyboard()
        )

    except Exception as exc:

        log.exception("Saving product failed")

        send(
            chat_id,
            f"ثبت محصول انجام نشد:\n{exc}"
        )

    return True


def handle_message(message):

    chat = message.get("chat") or {}
    chat_id = chat.get("id")

    user_id = get_user_id(message)

    if not chat_id or not is_admin(user_id):
        return

    text = (
        message.get("text")
        or message.get("caption")
        or ""
    ).strip()

    if text.startswith("/start"):
        awaiting_rules.discard(user_id)
        send(
            chat_id,
            "ربات پردازش محصولات گام استایل فعال است.\n\n"
            "عملیات موردنظر را از منوی پایین انتخاب کن.",
            main_menu_keyboard()
        )
        return

    if text == "➕ ثبت محصول جدید":
        awaiting_rules.discard(user_id)
        send(
            chat_id,
            "پست محصول را همراه تصویر و متن مشخصات برای من بفرست.",
            main_menu_keyboard()
        )
        return

    if text == "💰 مشاهده قوانین سود":
        awaiting_rules.discard(user_id)
        show_rules(chat_id)
        return

    if text == "⚙️ تنظیم قوانین سود":
        awaiting_rules.discard(user_id)
        database.clear_session(user_id)
        open_profit_menu(chat_id)
        return

    if text == "❌ لغو عملیات" or text.startswith("/cancel"):
        awaiting_rules.discard(user_id)
        database.clear_session(user_id)
        database.clear_state(user_id)
        send(
            chat_id,
            "عملیات لغو شد.",
            main_menu_keyboard()
        )
        return

    if text == "ℹ️ راهنما":
        send(
            chat_id,
            "راهنمای ربات پردازش محصولات گام استایل\n\n"
            "• ثبت محصول: پست دارای تصویر و مشخصات را ارسال کن.\n"
            "• مشاهده قوانین سود: قوانین فعلی را نمایش می‌دهد.\n"
            "• تنظیم قوانین سود: بازه‌های سود را طبق نمونه ارسال کن.\n"
            "• پس از تأیید محصول، موجودی را به عدد وارد کن.",
            main_menu_keyboard()
        )
        return

    if handle_profit_message(user_id, chat_id, text):
        return

    if user_id in awaiting_rules:
        awaiting_rules.discard(user_id)
        handle_set_rules(chat_id, "/setrules\n" + text)
        return

    # پشتیبانی از دستورات قدیمی برای سازگاری
    if text.startswith("/rules"):
        show_rules(chat_id)
        return

    if text.startswith("/setrules"):
        handle_set_rules(chat_id, text)
        return

    if handle_stock_message(
        user_id,
        chat_id,
        text
    ):

        return

    handle_new_product(
        message,
        chat_id
    )


def handle_callback(callback):

    user = callback.get("from") or {}

    user_id = int(user.get("id", 0))

    if not is_admin(user_id):
        return

    data = str(
        callback.get("data") or ""
    )

    callback_id = callback.get("id")

    message = callback.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")

    if not chat_id:
        return

    try:

        if handle_profit_callback(callback):
            return

        if data.startswith("approve:"):

            pending_id = int(
                data.split(":", 1)[1]
            )

            product = approve_pending(
                pending_id
            )

            database.set_state(
                user_id,
                "awaiting_stock",
                pending_id
            )

            api.answer(
                callback_id,
                "محصول تأیید شد."
            )

            send(
                chat_id,
                "محصول تأیید شد.\n\n"
                f"نام: {product['title']}\n"
                f"قیمت فروش: {format_price(product['sale_price'])} تومان\n\n"
                "حالا موجودی محصول را به عدد وارد کن.\n"
                "مثلاً: 12\n\n"
                "برای لغو /cancel را بفرست."
            )

        elif data.startswith("reject:"):

            pending_id = int(
                data.split(":", 1)[1]
            )

            reject_pending(
                pending_id
            )

            api.answer(
                callback_id,
                "محصول رد شد."
            )

            send(
                chat_id,
                "محصول رد شد و در فروشگاه ثبت نشد."
            )

    except Exception as exc:

        log.exception("Callback processing failed")

        api.answer(
            callback_id,
            "عملیات انجام نشد."
        )

        send(
            chat_id,
            f"خطا:\n{exc}"
        )


def handle_update(update):

    if "message" in update:

        handle_message(
            update["message"]
        )

    elif "callback_query" in update:

        handle_callback(
            update["callback_query"]
        )


def main():

    database.init_db()

    log.info("Processor bot started.")

    last_update_id = database.get_last_update_id()

    while True:

        try:

            updates = api.updates(
                offset=last_update_id + 1,
                timeout=config.POLLING_TIMEOUT
            )

            for update in updates:

                update_id = int(
                    update["update_id"]
                )

                if update_id <= last_update_id:
                    continue

                try:

                    handle_update(update)

                except Exception:

                    log.exception(
                        "Update handling failed: %s",
                        update_id
                    )

                    try:
                        api.send(
                            config.ADMIN_ID,
                            "در پردازش یک پیام خطای داخلی رخ داد. گزارش در کنسول ثبت شد."
                        )
                    except Exception:
                        pass

                database.mark_update_processed(
                    update_id
                )

                last_update_id = update_id

        except KeyboardInterrupt:
            break

        except Exception:

            log.exception("Polling error")

            time.sleep(4)

    api.close()


if __name__ == "__main__":
    main()