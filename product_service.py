
import json

from datetime import datetime, timezone

from shared import database


def now():

    return datetime.now(
        timezone.utc
    ).isoformat()


def format_price(price):

    return f"{int(price):,}"


def build_caption(product, internal_code):

    marketing = str(
        product["marketing_text"] or ""
    ).strip()

    sale_price = format_price(
        product["sale_price"]
    )

    parts = []

    if marketing:
        parts.append(marketing)

    parts.append(
        f"💰 قیمت فروش: {sale_price} تومان"
    )

    parts.append(
        f"🆔 کد محصول: {internal_code}"
    )

    return "\n\n".join(parts)


def create_store_product(pending_id, stock):

    stock = int(stock)

    if stock < 0:
        raise ValueError(
            "موجودی نمی‌تواند منفی باشد."
        )

    with database.connect() as con:

        con.execute("BEGIN IMMEDIATE")

        pending = con.execute("""
            SELECT *
            FROM processor_pending
            WHERE id = ?
              AND status = 'awaiting_stock'
        """, (
            int(pending_id),
        )).fetchone()

        if not pending:
            raise ValueError(
                "محصول در وضعیت انتظار ثبت موجودی نیست."
            )

        existing = con.execute("""
            SELECT internal_code
            FROM processor_sources
            WHERE supplier_id = ?
        """, (
            pending["supplier_id"],
        )).fetchone()

        if existing:
            raise ValueError(
                "این شناسه قبلاً در فروشگاه ثبت شده است."
            )

        sequence = con.execute("""
            SELECT value
            FROM processor_meta
            WHERE key = 'product_code_sequence'
        """).fetchone()

        number = (
            int(sequence["value"]) + 1
            if sequence else 1
        )

        internal_code = f"GS-{number:06d}"

        con.execute("""
            INSERT INTO processor_meta(key, value)
            VALUES ('product_code_sequence', ?)

            ON CONFLICT(key)
            DO UPDATE SET value = excluded.value
        """, (str(number),))

        timestamp = now()

        attributes = json.loads(
            pending["attributes_json"] or "{}"
        )

        caption = build_caption(
            dict(pending),
            internal_code
        )

        cursor = con.execute("""
            INSERT INTO products (
                title,
                description,
                image_file_id,
                category,
                attributes,
                active,
                created_at,
                updated_at,
                original_caption
            )
            VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)
        """, (
            pending["title"],
            pending["marketing_text"],
            pending["image_file_id"],
            pending["category"],
            json.dumps(
                attributes,
                ensure_ascii=False
            ),
            timestamp,
            timestamp,
            caption
        ))

        product_id = cursor.lastrowid

        con.execute("""
            INSERT INTO variants (
                product_id,
                title,
                price,
                stock,
                attributes,
                active,
                created_at
            )
            VALUES (?, ?, ?, ?, '{}', 1, ?)
        """, (
            product_id,
            pending["variant_title"],
            pending["sale_price"],
            stock,
            timestamp
        ))

        con.execute("""
            INSERT INTO product_images (
                product_id,
                file_id,
                position,
                created_at
            )
            VALUES (?, ?, 0, ?)
        """, (
            product_id,
            pending["image_file_id"],
            timestamp
        ))

        con.execute("""
            INSERT INTO processor_sources (
                supplier_id,
                product_id,
                internal_code,
                created_at
            )
            VALUES (?, ?, ?, ?)
        """, (
            pending["supplier_id"],
            product_id,
            internal_code,
            timestamp
        ))

        con.execute("""
            UPDATE processor_pending
            SET status = 'approved',
                internal_code = ?,
                store_product_id = ?
            WHERE id = ?
        """, (
            internal_code,
            product_id,
            int(pending_id)
        ))

        return {
            "product_id": product_id,
            "internal_code": internal_code,
            "sale_price": int(pending["sale_price"]),
            "purchase_price": int(pending["purchase_price"]),
            "profit": int(pending["profit"]),
            "stock": stock,
            "title": pending["title"]
        }
