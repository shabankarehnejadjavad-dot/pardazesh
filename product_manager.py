
from shared import database
from shared.product_service import create_store_product


def approve_pending(pending_id):

    product = database.get_pending(
        pending_id
    )

    if not product:
        raise ValueError(
            "محصول پیدا نشد."
        )

    if product["status"] != "pending":
        raise ValueError(
            "وضعیت محصول قابل تأیید نیست."
        )

    database.set_pending_status(
        pending_id,
        "awaiting_stock"
    )

    return product


def reject_pending(pending_id):

    product = database.get_pending(
        pending_id
    )

    if not product or product["status"] != "pending":
        raise ValueError(
            "محصول قابل رد نیست."
        )

    database.set_pending_status(
        pending_id,
        "rejected"
    )


def finish_product(pending_id, stock):

    return create_store_product(
        pending_id,
        stock
    )
