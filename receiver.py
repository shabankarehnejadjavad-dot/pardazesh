
def extract_message_content(message):
    """
    استخراج متن و شناسه تصویر از پیام دریافتی بله.

    خروجی:
    {
        "text": "...",
        "image_file_id": "..."
    }
    """

    if not isinstance(message, dict):
        return {
            "text": "",
            "image_file_id": None
        }

    # استخراج متن یا کپشن پیام
    text = (
        message.get("caption")
        or message.get("text")
        or ""
    )

    # استخراج تصویر از بخش photo
    image_file_id = None
    photos = message.get("photo") or []

    if isinstance(photos, list) and photos:
        # معمولاً آخرین تصویر، بزرگ‌ترین اندازه است.
        largest_photo = photos[-1]

        if isinstance(largest_photo, dict):
            image_file_id = largest_photo.get("file_id")

    # پشتیبانی از تصویر ارسال‌شده به‌صورت document
    if not image_file_id:
        document = message.get("document") or {}

        if isinstance(document, dict):
            mime_type = document.get("mime_type", "")

            if mime_type.startswith("image/"):
                image_file_id = document.get("file_id")

    return {
        "text": str(text),
        "image_file_id": image_file_id
    }

