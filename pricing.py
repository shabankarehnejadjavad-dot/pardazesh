
from shared import database


def normalize_digits(value):

    return str(value).translate(
        str.maketrans(
            "۰۱۲۳۴۵۶۷۸۹",
            "0123456789"
        )
    )


def parse_rules(text):

    text = normalize_digits(text)

    rules = []

    for line in text.splitlines():

        line = line.strip()

        if not line:
            continue

        if ":" not in line:
            raise ValueError(
                "قالب قانون سود اشتباه است."
            )

        price_range, profit_text = line.split(
            ":",
            1
        )

        if "-" not in price_range:
            raise ValueError(
                "بازه قیمت باید با خط تیره جدا شود."
            )

        minimum_text, maximum_text = price_range.split(
            "-",
            1
        )

        minimum = int(minimum_text.strip())

        maximum = (
            None
            if maximum_text.strip() == "*"
            else int(maximum_text.strip())
        )

        profit = int(profit_text.strip())

        if minimum < 0 or profit < 0:
            raise ValueError(
                "قیمت و سود نمی‌توانند منفی باشند."
            )

        if maximum is not None and maximum < minimum:
            raise ValueError(
                "حداکثر بازه از حداقل کمتر است."
            )

        rules.append({
            "minimum": minimum,
            "maximum": maximum,
            "profit": profit
        })

    if not rules:
        raise ValueError(
            "هیچ قانون سودی وارد نشده است."
        )

    rules.sort(
        key=lambda item: item["minimum"]
    )

    for index in range(len(rules) - 1):

        current = rules[index]
        next_rule = rules[index + 1]

        if current["maximum"] is None:
            raise ValueError(
                "بازه نامحدود باید آخرین قانون باشد."
            )

        if current["maximum"] >= next_rule["minimum"]:
            raise ValueError(
                "بازه‌های سود نباید هم‌پوشانی داشته باشند."
            )

    return rules


def save_rules(text):

    rules = parse_rules(text)

    database.save_profit_rules(rules)

    return rules


def calculate_price(purchase_price):

    rules = database.get_profit_rules()

    for rule in rules:

        minimum = rule["minimum"]
        maximum = rule["maximum"]

        if purchase_price < minimum:
            continue

        if maximum is not None and purchase_price > maximum:
            continue

        profit = rule["profit"]

        return {
            "profit": profit,
            "sale_price": purchase_price + profit
        }

    raise ValueError(
        "برای این قیمت، قانون سود تعریف نشده است."
    )


def format_price(price):

    return f"{int(price):,}"
