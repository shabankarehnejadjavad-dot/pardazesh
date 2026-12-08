import logging
import time

from processor_bot import config
from processor_bot.bale_api import BaleAPI
from processor_bot.receiver import extract_message_content
from processor_bot.keyboards import main_menu_keyboard, review_keyboard
from processor_bot.parser import parse_product
from processor_bot.pricing import calculate_price, format_price
from processor_bot.product_manager import (
    approve_pending,
    reject_pending,
    finish_product,
)
from processor_bot.profit_rules_ui import (
    open_profit_menu,
    handle_profit_message,
    handle_profit_callback,
)
from shared import database


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("GamStyleProcessor")

api = BaleAPI(config.BOT_TOKEN)


def send(chat_id, text, keyboard=None):
    """Send a message through the shared Bale API client."""
    return api.send(chat_id, text, keyboard)


def get_user_id(message):
    user = message.get("from") or {}
    try:
        return int(user.get("id", 0))
    except (TypeError, ValueError):
        return 0


def is_admin(user_id):
    try:
        return int(user_id) == config.ADMIN_ID
    except (TypeError, ValueError):
        return False


def answer_callback(callback_id, text=""):
    """Answer a callback without allowing an answer failure to hide the real error."""
    if not callback_id:
        return
    try:
        api.answer(callback_id, text)
    except Exception:
        log.exception("Could not answer callback query")


def show_rules(chat_id):
    rules = database.get_profit_rules()

    if not rules:
        send(
            chat_id,
            "هنوز هیچ قانون سودی ثبت نشده است.\n"
            "برای ساخت اولین قانون، دکمه «⚙️ تنظیم قوانین سود» را بزن.",
            main_menu_keyboard(),
        )
        return

    lines = ["📋 قوانین فعال سود", ""]
    for index, rule in enumerate(rules, start=1):
        maximum = (
            format_price(rule["maximum"])
            if rule["maximum"] is not None
            else "بدون سقف"
        )
        lines.append(
            f"قانون {index}\n"
            f"بازه قیمت خرید: {format_price(rule['minimum'])} تا {maximum} تومان\n"
            f"سود ثابت: {format_price(rule['profit'])} تومان"
        )

    send(chat_id, "\n\n".join(lines), main_menu_keyboard())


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
        "برای ادامه، محصول را تأیید یا رد کن."
    )
    api.send_photo(
        chat_id,
        image_file_id,
        caption,
        review_keyboard(pending_id),
    )


def handle_new_product(message, chat_id):
    content = extract_message_content(message)

    if not content.get("image_file_id"):
        send(
            chat_id,
            "تصویر محصول پیدا نشد.\n"
            "پست تأمین‌کننده را همراه تصویر و متن مشخصات ارسال کن.",
            main_menu_keyboard(),
        )
        return

    product_text = (content.get("text") or "").strip()
    if not product_text:
        send(chat_id, "متن مشخصات محصول پیدا نشد.", main_menu_keyboard())
        return

    try:
        product = parse_product(product_text)

        duplicate = database.is_duplicate(product["supplier_id"])
        if duplicate["duplicate"]:
            old_code = duplicate.get("internal_code") or ""
            message_text = "این شناسه قبلاً دریافت یا در فروشگاه ثبت شده است."
            if old_code:
                message_text += f"\nکد داخلی قبلی: {old_code}"
            send(chat_id, message_text, main_menu_keyboard())
            return

        price_data = calculate_price(product["purchase_price"])
        product.update(price_data)

        pending_id = database.create_pending(
            product,
            content["image_file_id"],
            price_data,
        )

        show_product_preview(
            chat_id,
            product,
            content["image_file_id"],
            pending_id,
        )

    except Exception as exc:
        log.exception("Product processing failed")
        send(
            chat_id,
            f"پردازش محصول انجام نشد:\n{exc}",
            main_menu_keyboard(),
        )


def handle_stock_message(user_id, chat_id, text):
    state = database.get_state(user_id)
    if not state or state.get("state") != "awaiting_stock":
        return False

    normalized = str(text).translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    ).strip()

    if not normalized.isdigit():
        send(chat_id, "موجودی باید یک عدد صحیح باشد. مثال: ۱۲")
        return True

    stock = int(normalized)
    if stock <= 0:
        send(chat_id, "موجودی باید بیشتر از صفر باشد.")
        return True

    try:
        result = finish_product(state["pending_id"], stock)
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
            "اکنون می‌توانی محصول را از پنل مدیریت فروشگاه منتشر کنی.",
            main_menu_keyboard(),
        )
    except Exception as exc:
        log.exception("Saving product failed")
        send(chat_id, f"ثبت محصول انجام نشد:\n{exc}", main_menu_keyboard())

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
        send(
            chat_id,
            "ربات پردازش محصولات گام استایل فعال است.\n\n"
            "عملیات موردنظر را از منوی پایین انتخاب کن.",
            main_menu_keyboard(),
        )
        return

    if text in {"❌ لغو عملیات", "/cancel"}:
        database.clear_session(user_id)
        database.clear_state(user_id)
        send(chat_id, "عملیات جاری لغو شد.", main_menu_keyboard())
        return

    if text == "➕ ثبت محصول جدید":
        database.clear_session(user_id)
        send(
            chat_id,
            "اکنون پست تأمین‌کننده را همراه تصویر و متن مشخصات ارسال کن.",
            main_menu_keyboard(),
        )
        return

    if text == "💰 مشاهده قوانین سود":
        database.clear_session(user_id)
        show_rules(chat_id)
        return

    if text == "⚙️ تنظیم قوانین سود":
        database.clear_session(user_id)
        open_profit_menu(chat_id)
        return

    if text == "ℹ️ راهنما":
        send(
            chat_id,
            "راهنمای ربات پردازش محصولات گام استایل\n\n"
            "• ثبت محصول: پست تأمین‌کننده را همراه تصویر و مشخصات ارسال کن.\n"
            "• مشاهده قوانین سود: قوانین فعال را نمایش می‌دهد.\n"
            "• تنظیم قوانین سود: افزودن، ویرایش، حذف و محاسبه آزمایشی با دکمه انجام می‌شود.\n"
            "• پس از تأیید محصول، موجودی آن را به عدد وارد کن.\n"
            "• برای لغو هر عملیات، دکمه «❌ لغو عملیات» را بزن.",
            main_menu_keyboard(),
        )
        return

    # متن‌هایی که در انتظار ورودی یکی از مراحل مدیریت سود هستند،
    # باید پیش از پردازش محصول به رابط قوانین سود برسند.
    if handle_profit_message(user_id, chat_id, text):
        return

    if handle_stock_message(user_id, chat_id, text):
        return

    # پیام‌های دارای عکس یا متن مشخصات در این مرحله به‌عنوان پست محصول بررسی می‌شوند.
    handle_new_product(message, chat_id)


def handle_callback(callback):
    user = callback.get("from") or {}
    user_id = get_user_id({"from": user})

    if not is_admin(user_id):
        return

    message = callback.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    callback_id = callback.get("id")
    data = str(callback.get("data") or "")

    if not chat_id:
        answer_callback(callback_id, "گفت‌وگو پیدا نشد.")
        return

    # همه callbackهای مدیریت سود با پیشوند pr: در رابط اختصاصی پردازش می‌شوند.
    try:
        if handle_profit_callback(callback):
            return
    except Exception:
        log.exception("Profit rules callback failed")
        answer_callback(callback_id, "عملیات مدیریت سود انجام نشد.")
        send(chat_id, "در مدیریت قوانین سود خطایی رخ داد.", main_menu_keyboard())
        return

    try:
        if data.startswith("approve:"):
            pending_id = int(data.split(":", 1)[1])
            product = approve_pending(pending_id)

            database.set_state(user_id, "awaiting_stock", pending_id)

            answer_callback(callback_id, "محصول تأیید شد.")
            send(
                chat_id,
                "محصول تأیید شد.\n\n"
                f"نام: {product['title']}\n"
                f"قیمت فروش: {format_price(product['sale_price'])} تومان\n\n"
                "حالا موجودی محصول را به عدد وارد کن.\n"
                "مثال: ۱۲",
            )
            return

        if data.startswith("reject:"):
            pending_id = int(data.split(":", 1)[1])
            reject_pending(pending_id)

            answer_callback(callback_id, "محصول رد شد.")
            send(
                chat_id,
                "محصول رد شد و در فروشگاه ثبت نشد.",
                main_menu_keyboard(),
            )
            return

        answer_callback(callback_id, "این دکمه شناخته نشد.")

    except Exception as exc:
        log.exception("Callback processing failed")
        answer_callback(callback_id, "عملیات انجام نشد.")
        send(chat_id, f"خطا در انجام عملیات:\n{exc}", main_menu_keyboard())


def handle_update(update):
    if "message" in update:
        handle_message(update["message"])
    elif "callback_query" in update:
        handle_callback(update["callback_query"])


def main():
    database.init_db()
    log.info("Gam Style processor bot started.")

    last_update_id = database.get_last_update_id()

    try:
        while True:
            try:
                updates = api.updates(
                    offset=last_update_id + 1,
                    timeout=config.POLLING_TIMEOUT,
                ) or []

                for update in updates:
                    update_id = int(update["update_id"])
                    if update_id <= last_update_id:
                        continue

                    try:
                        handle_update(update)
                    except Exception:
                        log.exception("Update handling failed: %s", update_id)
                        try:
                            send(
                                config.ADMIN_ID,
                                "در پردازش یک پیام خطای داخلی رخ داد. گزارش در کنسول ثبت شد.",
                            )
                        except Exception:
                            log.exception("Could not notify admin")

                    database.mark_update_processed(update_id)
                    last_update_id = update_id

            except KeyboardInterrupt:
                raise
            except Exception:
                log.exception("Polling error")
                time.sleep(4)

    except KeyboardInterrupt:
        log.info("Processor bot stopped by user.")
    finally:
        api.close()


if __name__ == "__main__":
    main()
