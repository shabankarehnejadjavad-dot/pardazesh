
import re


DIGIT_MAP = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789"
)


def normalize_text(text):

    text = str(text or "").translate(DIGIT_MAP)

    text = text.replace("٬", ",")
    text = text.replace("،", ",")

    return text


def extract_field(text, name):

    pattern = (
        rf"^\s*{re.escape(name)}\s*[:：]\s*(.*?)\s*$"
    )

    match = re.search(
        pattern,
        text,
        re.MULTILINE
    )

    return match.group(1).strip() if match else ""


def extract_price(text):

    section = re.search(
        r"نوع\s*و\s*قیمت\s*[:：]?\s*(.*?)(?:\n\s*\n|$)",
        text,
        re.DOTALL
    )

    if not section:
        raise ValueError(
            "بخش «نوع و قیمت» پیدا نشد."
        )

    pattern = re.search(
        r"(مردانه|زنانه|یونیسکس|بچه\s*گانه)"
        r"\s*[:：]\s*([\d,]+)\s*(تومان|ریال)",
        section.group(1)
    )

    if not pattern:
        raise ValueError(
            "قیمت معتبر محصول پیدا نشد."
        )

    variant = pattern.group(1).strip()

    amount = int(
        pattern.group(2).replace(",", "")
    )

    currency = pattern.group(3)

    if currency == "ریال":

        if amount % 10 != 0:
            raise ValueError(
                "مبلغ ریالی قابل تبدیل دقیق به تومان نیست."
            )

        amount //= 10

    if amount <= 0:
        raise ValueError("قیمت نامعتبر است.")

    return variant, amount


def extract_marketing_text(text):

    parts = re.split(
        r"\n\s*\n",
        text,
        maxsplit=1
    )

    if len(parts) == 2:
        return parts[1].strip()

    return ""


def parse_product(raw_text):

    text = normalize_text(raw_text)

    supplier_id = extract_field(
        text,
        "شناسه"
    )

    supplier_id = supplier_id.lstrip("#").strip()

    if not re.fullmatch(r"[A-Za-z0-9_-]+", supplier_id):
        raise ValueError(
            "شناسه تأمین‌کننده معتبر نیست."
        )

    title = extract_field(
        text,
        "نام"
    )

    if not title:
        raise ValueError(
            "نام محصول پیدا نشد."
        )

    material = extract_field(
        text,
        "جنس"
    )

    color = extract_field(
        text,
        "رنگ بندی"
    ) or extract_field(
        text,
        "رنگ‌بندی"
    )

    variant, purchase_price = extract_price(text)

    if "ساعت" in title or "CASIO" in text.upper() or "کاسیو" in text:
        category = "watch"
    elif "کفش" in title:
        category = "shoes"
    elif "لباس" in title or "تیشرت" in title:
        category = "clothing"
    else:
        category = "other"

    brand = ""

    if "CASIO" in text.upper() or "کاسیو" in text:
        brand = "CASIO"

    attributes = {
        "supplier_id": "#" + supplier_id,
        "brand": brand,
        "gender": variant,
        "strap_material": material,
        "color": color
    }

    attributes = {
        key: value
        for key, value in attributes.items()
        if value
    }

    return {
        "supplier_id": supplier_id,
        "title": title,
        "variant_title": variant,
        "purchase_price": purchase_price,
        "category": category,
        "marketing_text": extract_marketing_text(text),
        "original_caption": text,
        "attributes": attributes
    }
