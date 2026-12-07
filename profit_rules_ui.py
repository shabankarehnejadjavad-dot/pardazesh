from processor_bot import config
from shared import database
from processor_bot.pricing import calculate_price, format_price, normalize_digits


def _send(chat_id, text, keyboard=None):
    from processor_bot.bale_api import BaleAPI
    api = BaleAPI(config.BOT_TOKEN)
    try:
        api.send(chat_id, text, keyboard)
    finally:
        api.close()


def _keyboard(rows):
    return {"inline_keyboard": rows}


def _menu_keyboard():
    return _keyboard([
        [{"text": "➕ افزودن قانون", "callback_data": "pr:add"}],
        [{"text": "✏️ ویرایش مبلغ سود", "callback_data": "pr:edit"}],
        [{"text": "🗑 حذف قانون", "callback_data": "pr:delete"}],
        [{"text": "🧮 محاسبه آزمایشی", "callback_data": "pr:test"}],
    ])


def _rules():
    return database.get_profit_rules()


def _fmt(value):
    return "بدون سقف" if value is None else format_price(value)


def _rules_text():
    rules = _rules()
    if not rules:
        return "هنوز قانونی ثبت نشده است."
    lines = ["📋 قوانین فعال سود", ""]
    for index, rule in enumerate(rules, 1):
        lines.append(
            f"قانون {index}\n"
            f"بازه خرید: {_fmt(rule['minimum'])} تا {_fmt(rule['maximum'])} تومان\n"
            f"سود ثابت: {format_price(rule['profit'])} تومان"
        )
    return "\n\n".join(lines)


def _parse_amount(text, allow_unlimited=False):
    value = normalize_digits(text).replace(",", "").replace("٬", "").strip()
    if allow_unlimited and value in {"*", "بدون سقف", "نامحدود"}:
        return None
    if not value.isdigit():
        raise ValueError("لطفاً مبلغ را فقط به‌صورت عدد وارد کن.")
    amount = int(value)
    if amount < 0:
        raise ValueError("مبلغ نمی‌تواند منفی باشد.")
    return amount


def _set(user_id, action, payload=None):
    database.set_session(user_id, action, payload or {})


def _clear(user_id):
    database.clear_session(user_id)


def open_profit_menu(chat_id):
    _send(
        chat_id,
        _rules_text() + "\n\nاز دکمه‌های زیر برای مدیریت قوانین استفاده کن.",
        _menu_keyboard()
    )


def handle_profit_message(user_id, chat_id, text):
    session = database.get_session(user_id)
    if not session:
        return False

    action = session["action"]
    payload = session["payload"]

    try:
        if action == "first_max":
            maximum = _parse_amount(text, allow_unlimited=True)
            payload["maximum"] = maximum
            _set(user_id, "first_profit", payload)
            _send(chat_id, "مبلغ سود ثابت اولین بازه را به تومان وارد کن.")
            return True

        if action == "first_profit":
            profit = _parse_amount(text)
            payload["profit"] = profit
            _set(user_id, "first_confirm", payload)
            _send(
                chat_id,
                "پیش‌نمایش اولین قانون\\n\\n"
                f"بازه خرید: ۰ تا {_fmt(payload['maximum'])} تومان\\n"
                f"سود ثابت: {format_price(profit)} تومان",
                _keyboard([
                    [{"text": "✅ تأیید و ذخیره", "callback_data": "pr:confirm_first"}],
                    [{"text": "لغو", "callback_data": "pr:cancel"}],
                ])
            )
            return True

        if action == "add_split":
            split = _parse_amount(text)
            rule = payload["rule"]
            if split <= rule["minimum"]:
                raise ValueError("مبلغ شروع قانون جدید باید از حداقل بازه فعلی بیشتر باشد.")
            if rule["maximum"] is not None and split > rule["maximum"]:
                raise ValueError("مبلغ شروع قانون جدید خارج از بازه انتخاب‌شده است.")
            payload["split"] = split
            _set(user_id, "add_profit", payload)
            _send(chat_id, "مبلغ سود ثابت قانون جدید را به تومان وارد کن.")
            return True

        if action == "add_profit":
            profit = _parse_amount(text)
            rule = payload["rule"]
            split = payload["split"]
            maximum = rule["maximum"]
            preview = (
                "پیش‌نمایش قانون جدید\n\n"
                f"بازه جدید: {format_price(split)} تا {_fmt(maximum)} تومان\n"
                f"سود جدید: {format_price(profit)} تومان\n\n"
                f"بازه قبلی به {format_price(split - 1)} تومان ختم می‌شود و سود قبلی‌اش حفظ خواهد شد."
            )
            payload["profit"] = profit
            _set(user_id, "add_confirm", payload)
            _send(chat_id, preview, _keyboard([
                [{"text": "✅ تأیید و ذخیره", "callback_data": "pr:confirm_add"}],
                [{"text": "لغو", "callback_data": "pr:cancel"}],
            ]))
            return True

        if action == "edit_profit":
            profit = _parse_amount(text)
            payload["profit"] = profit
            rule = payload["rule"]
            _set(user_id, "edit_confirm", payload)
            _send(
                chat_id,
                "پیش‌نمایش ویرایش\n\n"
                f"بازه: {_fmt(rule['minimum'])} تا {_fmt(rule['maximum'])} تومان\n"
                f"سود قبلی: {format_price(rule['profit'])} تومان\n"
                f"سود جدید: {format_price(profit)} تومان",
                _keyboard([
                    [{"text": "✅ تأیید و ذخیره", "callback_data": "pr:confirm_edit"}],
                    [{"text": "لغو", "callback_data": "pr:cancel"}],
                ])
            )
            return True

        if action == "test_price":
            price = _parse_amount(text)
            result = calculate_price(price)
            _clear(user_id)
            _send(
                chat_id,
                "🧮 نتیجه محاسبه آزمایشی\n\n"
                f"قیمت خرید: {format_price(price)} تومان\n"
                f"سود اعمال‌شده: {format_price(result['profit'])} تومان\n"
                f"قیمت فروش: {format_price(result['sale_price'])} تومان",
                _menu_keyboard()
            )
            return True

    except ValueError as exc:
        _send(chat_id, f"ورودی معتبر نیست: {exc}\nدوباره وارد کن یا «لغو عملیات» را بزن.")
        return True
    except Exception as exc:
        _send(chat_id, f"عملیات انجام نشد: {exc}", _menu_keyboard())
        _clear(user_id)
        return True

    return False


def handle_profit_callback(callback):
    data = str(callback.get("data") or "")
    if not data.startswith("pr:"):
        return False

    from processor_bot.bale_api import BaleAPI
    api = BaleAPI(config.BOT_TOKEN)
    user = callback.get("from") or {}
    user_id = int(user.get("id", 0))
    message = callback.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    callback_id = callback.get("id")

    try:
        if data == "pr:cancel":
            _clear(user_id)
            api.answer(callback_id, "عملیات لغو شد.")
            api.send(chat_id, "عملیات لغو شد.", _menu_keyboard())
            return True

        rules = _rules()

        if data == "pr:add":
            if not rules:
                _set(user_id, "first_profit", {"maximum": None})
                api.answer(callback_id)
                api.send(chat_id, "هنوز قانونی وجود ندارد. مبلغ سود ثابت اولین قانون را به تومان وارد کن. این قانون از صفر تا بدون سقف اعمال می‌شود.")
                return True
            rows = [[{
                "text": f"قانون {i + 1}: {_fmt(r['minimum'])} تا {_fmt(r['maximum'])}",
                "callback_data": f"pr:split:{r['id']}"
            }] for i, r in enumerate(rules)]
            rows.append([{"text": "لغو", "callback_data": "pr:cancel"}])
            api.answer(callback_id)
            api.send(chat_id, "قانونی را انتخاب کن که می‌خواهی از داخل بازه آن، یک بازه جدید بسازی:", _keyboard(rows))
            return True

        if data.startswith("pr:split:"):
            rule_id = int(data.rsplit(":", 1)[1])
            rule = next((r for r in rules if r["id"] == rule_id), None)
            if not rule:
                raise ValueError("قانون انتخاب‌شده پیدا نشد.")
            _set(user_id, "add_split", {"rule": rule})
            api.answer(callback_id)
            api.send(chat_id, f"قیمت شروع بازه جدید را وارد کن. باید بیشتر از {format_price(rule['minimum'])} تومان باشد.")
            return True

        if data == "pr:edit":
            if not rules:
                api.answer(callback_id, "قانونی برای ویرایش وجود ندارد.")
                return True
            rows = [[{
                "text": f"قانون {i + 1}: سود {format_price(r['profit'])} تومان",
                "callback_data": f"pr:edit:{r['id']}"
            }] for i, r in enumerate(rules)]
            rows.append([{"text": "لغو", "callback_data": "pr:cancel"}])
            api.answer(callback_id)
            api.send(chat_id, "قانون موردنظر را برای تغییر مبلغ سود انتخاب کن:", _keyboard(rows))
            return True

        if data.startswith("pr:edit:"):
            rule_id = int(data.rsplit(":", 1)[1])
            rule = next((r for r in rules if r["id"] == rule_id), None)
            if not rule:
                raise ValueError("قانون انتخاب‌شده پیدا نشد.")
            _set(user_id, "edit_profit", {"rule": rule})
            api.answer(callback_id)
            api.send(chat_id, f"مبلغ سود جدید را برای بازه {_fmt(rule['minimum'])} تا {_fmt(rule['maximum'])} تومان وارد کن.")
            return True

        if data == "pr:delete":
            if len(rules) <= 1:
                api.answer(callback_id, "حداقل یک قانون باید باقی بماند.")
                return True
            rows = [[{
                "text": f"حذف قانون {i + 1}: {_fmt(r['minimum'])} تا {_fmt(r['maximum'])}",
                "callback_data": f"pr:delete_confirm:{r['id']}"
            }] for i, r in enumerate(rules)]
            rows.append([{"text": "لغو", "callback_data": "pr:cancel"}])
            api.answer(callback_id)
            api.send(chat_id, "با حذف هر قانون، بازه آن به قانون مجاور منتقل می‌شود. قانون موردنظر را انتخاب کن:", _keyboard(rows))
            return True

        if data.startswith("pr:delete_confirm:"):
            rule_id = int(data.rsplit(":", 1)[1])
            index = next((i for i, r in enumerate(rules) if r["id"] == rule_id), None)
            if index is None or len(rules) <= 1:
                raise ValueError("این قانون قابل حذف نیست.")
            rule = rules[index]
            target = rules[index - 1] if index > 0 else rules[1]
            _set(user_id, "delete_confirm", {
                "rule_id": rule_id,
                "target_id": target["id"],
                "new_minimum": 0 if index == 0 else target["minimum"],
                "new_maximum": rule["maximum"] if index > 0 else target["maximum"],
                "deleted_range": [rule["minimum"], rule["maximum"]],
                "target_profit": target["profit"],
            })
            api.answer(callback_id)
            api.send(
                chat_id,
                "تأیید حذف قانون؟\n\n"
                f"بازه حذف‌شده: {_fmt(rule['minimum'])} تا {_fmt(rule['maximum'])}\n"
                f"این بازه با قانون مجاور ادغام می‌شود و سود آن بازه {format_price(target['profit'])} تومان خواهد بود.",
                _keyboard([
                    [{"text": "تأیید حذف", "callback_data": "pr:confirm_delete"}],
                    [{"text": "لغو", "callback_data": "pr:cancel"}],
                ])
            )
            return True

        if data == "pr:confirm_first":
            session = database.get_session(user_id)
            if not session or session["action"] != "first_confirm":
                raise ValueError("پیش‌نمایش قانون اول منقضی شده است.")
            p = session["payload"]
            database.add_profit_rule(0, p["maximum"], p["profit"])
            _clear(user_id)
            api.answer(callback_id, "اولین قانون ذخیره شد.")
            api.send(chat_id, _rules_text(), _menu_keyboard())
            return True

        if data == "pr:confirm_add":
            session = database.get_session(user_id)
            if not session or session["action"] != "add_confirm":
                raise ValueError("پیش‌نمایش افزودن منقضی شده است.")
            p = session["payload"]
            rule = p["rule"]
            split = p["split"]
            if rule["maximum"] is not None and split > rule["maximum"]:
                raise ValueError("بازه انتخابی دیگر معتبر نیست.")
            database.update_profit_rule(rule["id"], rule["minimum"], split - 1, rule["profit"])
            database.add_profit_rule(split, rule["maximum"], p["profit"])
            _clear(user_id)
            api.answer(callback_id, "قانون جدید ذخیره شد.")
            api.send(chat_id, _rules_text(), _menu_keyboard())
            return True

        if data == "pr:confirm_edit":
            session = database.get_session(user_id)
            if not session or session["action"] != "edit_confirm":
                raise ValueError("پیش‌نمایش ویرایش منقضی شده است.")
            p = session["payload"]
            rule = p["rule"]
            database.update_profit_rule(rule["id"], rule["minimum"], rule["maximum"], p["profit"])
            _clear(user_id)
            api.answer(callback_id, "قانون ویرایش شد.")
            api.send(chat_id, _rules_text(), _menu_keyboard())
            return True

        if data == "pr:confirm_delete":
            session = database.get_session(user_id)
            if not session or session["action"] != "delete_confirm":
                raise ValueError("پیش‌نمایش حذف منقضی شده است.")
            p = session["payload"]
            database.update_profit_rule(
                p["target_id"], p["new_minimum"], p["new_maximum"], p["target_profit"]
            )
            database.delete_profit_rule(p["rule_id"])
            _clear(user_id)
            api.answer(callback_id, "قانون حذف و بازه‌ها ادغام شدند.")
            api.send(chat_id, _rules_text(), _menu_keyboard())
            return True

        if data == "pr:test":
            _set(user_id, "test_price", {})
            api.answer(callback_id)
            api.send(chat_id, "قیمت خرید را به تومان وارد کن تا سود و قیمت فروش را آزمایشی محاسبه کنم.")
            return True

    except Exception as exc:
        api.answer(callback_id, "عملیات انجام نشد.")
        api.send(chat_id, f"خطا: {exc}", _menu_keyboard())
        return True
    finally:
        api.close()

    return True
