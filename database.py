
import sqlite3
import json

from contextlib import contextmanager
from datetime import datetime, timezone

from processor_bot.config import STORE_DB_PATH


def now():

    return datetime.now(
        timezone.utc
    ).isoformat()


@contextmanager
def connect():

    con = sqlite3.connect(
        str(STORE_DB_PATH),
        timeout=30
    )

    con.row_factory = sqlite3.Row

    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 30000")

    try:
        yield con
        con.commit()

    except Exception:
        con.rollback()
        raise

    finally:
        con.close()


def init_db():

    required = {
        "products": {
            "title",
            "description",
            "image_file_id",
            "category",
            "attributes",
            "active",
            "created_at",
            "updated_at",
            "original_caption"
        },
        "variants": {
            "product_id",
            "title",
            "price",
            "stock",
            "attributes",
            "active",
            "created_at"
        },
        "product_images": {
            "product_id",
            "file_id",
            "position",
            "created_at"
        }
    }

    with connect() as con:

        for table, expected in required.items():

            columns = {
                row["name"]
                for row in con.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            }

            missing = expected - columns

            if missing:
                raise RuntimeError(
                    f"ساختار جدول {table} ناسازگار است: {missing}"
                )

        con.executescript("""
        CREATE TABLE IF NOT EXISTS processor_pending (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_id TEXT NOT NULL,
            title TEXT NOT NULL,
            variant_title TEXT NOT NULL,
            purchase_price INTEGER NOT NULL,
            sale_price INTEGER NOT NULL,
            profit INTEGER NOT NULL,
            category TEXT NOT NULL,
            marketing_text TEXT DEFAULT '',
            original_caption TEXT DEFAULT '',
            attributes_json TEXT DEFAULT '{}',
            image_file_id TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TEXT NOT NULL,
            internal_code TEXT DEFAULT '',
            store_product_id INTEGER
        );

        CREATE INDEX IF NOT EXISTS
        idx_processor_pending_supplier
        ON processor_pending(supplier_id);

        CREATE TABLE IF NOT EXISTS processor_sources (
            supplier_id TEXT PRIMARY KEY,
            product_id INTEGER NOT NULL,
            internal_code TEXT UNIQUE NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS processor_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS processor_states (
            user_id INTEGER PRIMARY KEY,
            state TEXT NOT NULL,
            pending_id INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS processor_updates (
            update_id INTEGER PRIMARY KEY
        );

        CREATE TABLE IF NOT EXISTS profit_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            min_price INTEGER NOT NULL,
            max_price INTEGER,
            profit INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS processor_sessions (
            user_id INTEGER PRIMARY KEY,
            action TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL
        );
        """)


def is_duplicate(supplier_id):

    with connect() as con:

        pending = con.execute("""
            SELECT id, status
            FROM processor_pending
            WHERE supplier_id = ?
              AND status IN ('pending', 'awaiting_stock', 'approved')
            LIMIT 1
        """, (supplier_id,)).fetchone()

        source = con.execute("""
            SELECT internal_code
            FROM processor_sources
            WHERE supplier_id = ?
        """, (supplier_id,)).fetchone()

        return {
            "duplicate": bool(pending or source),
            "internal_code": (
                source["internal_code"]
                if source else ""
            )
        }


def create_pending(product, image_file_id, price_data):

    with connect() as con:

        con.execute("BEGIN IMMEDIATE")

        duplicate = con.execute("""
            SELECT supplier_id
            FROM processor_pending
            WHERE supplier_id = ?
              AND status IN ('pending', 'awaiting_stock', 'approved')
        """, (
            product["supplier_id"],
        )).fetchone()

        if duplicate:
            raise ValueError(
                "این شناسه قبلاً دریافت شده است."
            )

        duplicate = con.execute("""
            SELECT supplier_id
            FROM processor_sources
            WHERE supplier_id = ?
        """, (
            product["supplier_id"],
        )).fetchone()

        if duplicate:
            raise ValueError(
                "این محصول قبلاً در فروشگاه ثبت شده است."
            )

        cursor = con.execute("""
            INSERT INTO processor_pending (
                supplier_id,
                title,
                variant_title,
                purchase_price,
                sale_price,
                profit,
                category,
                marketing_text,
                original_caption,
                attributes_json,
                image_file_id,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
        """, (
            product["supplier_id"],
            product["title"],
            product["variant_title"],
            product["purchase_price"],
            price_data["sale_price"],
            price_data["profit"],
            product["category"],
            product["marketing_text"],
            product["original_caption"],
            json.dumps(
                product["attributes"],
                ensure_ascii=False
            ),
            image_file_id,
            now()
        ))

        return cursor.lastrowid


def get_pending(pending_id):

    with connect() as con:

        row = con.execute("""
            SELECT *
            FROM processor_pending
            WHERE id = ?
        """, (int(pending_id),)).fetchone()

        if not row:
            return None

        item = dict(row)

        item["attributes"] = json.loads(
            item.pop("attributes_json") or "{}"
        )

        return item


def set_pending_status(pending_id, status):

    with connect() as con:

        con.execute("""
            UPDATE processor_pending
            SET status = ?
            WHERE id = ?
        """, (
            status,
            int(pending_id)
        ))


def set_state(user_id, state, pending_id):

    with connect() as con:

        con.execute("""
            INSERT INTO processor_states (
                user_id, state, pending_id
            )
            VALUES (?, ?, ?)

            ON CONFLICT(user_id)
            DO UPDATE SET
                state = excluded.state,
                pending_id = excluded.pending_id
        """, (
            int(user_id),
            state,
            int(pending_id)
        ))


def get_state(user_id):

    with connect() as con:

        row = con.execute("""
            SELECT *
            FROM processor_states
            WHERE user_id = ?
        """, (
            int(user_id),
        )).fetchone()

        return dict(row) if row else None


def clear_state(user_id):

    with connect() as con:

        con.execute("""
            DELETE FROM processor_states
            WHERE user_id = ?
        """, (
            int(user_id),
        ))


def save_profit_rules(rules):

    with connect() as con:

        con.execute("BEGIN IMMEDIATE")

        con.execute("DELETE FROM profit_rules")

        for rule in rules:

            con.execute("""
                INSERT INTO profit_rules (
                    min_price,
                    max_price,
                    profit
                )
                VALUES (?, ?, ?)
            """, (
                rule["minimum"],
                rule["maximum"],
                rule["profit"]
            ))


def get_profit_rules():

    with connect() as con:

        rows = con.execute("""
            SELECT id, min_price, max_price, profit
            FROM profit_rules
            ORDER BY min_price
        """).fetchall()

        return [
            {
                "id": row["id"],
                "minimum": row["min_price"],
                "maximum": row["max_price"],
                "profit": row["profit"]
            }
            for row in rows
        ]


def get_last_update_id():

    with connect() as con:

        row = con.execute("""
            SELECT value
            FROM processor_meta
            WHERE key = 'last_update_id'
        """).fetchone()

        return int(row["value"]) if row else 0


def mark_update_processed(update_id):

    with connect() as con:

        con.execute("""
            INSERT OR IGNORE INTO processor_updates(update_id)
            VALUES (?)
        """, (int(update_id),))

        con.execute("""
            INSERT INTO processor_meta(key, value)
            VALUES ('last_update_id', ?)

            ON CONFLICT(key)
            DO UPDATE SET value = excluded.value
        """, (str(int(update_id)),))



def set_session(user_id, action, payload=None):
    with connect() as con:
        con.execute("""
            INSERT INTO processor_sessions (
                user_id, action, payload_json, updated_at
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                action = excluded.action,
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at
        """, (
            int(user_id),
            str(action),
            json.dumps(payload or {}, ensure_ascii=False),
            now()
        ))


def get_session(user_id):
    with connect() as con:
        row = con.execute("""
            SELECT action, payload_json
            FROM processor_sessions
            WHERE user_id = ?
        """, (int(user_id),)).fetchone()

        if not row:
            return None

        return {
            "action": row["action"],
            "payload": json.loads(row["payload_json"] or "{}")
        }


def clear_session(user_id):
    with connect() as con:
        con.execute(
            "DELETE FROM processor_sessions WHERE user_id = ?",
            (int(user_id),)
        )


def add_profit_rule(minimum, maximum, profit):
    with connect() as con:
        cursor = con.execute("""
            INSERT INTO profit_rules (min_price, max_price, profit)
            VALUES (?, ?, ?)
        """, (int(minimum), maximum, int(profit)))
        return cursor.lastrowid


def update_profit_rule(rule_id, minimum, maximum, profit):
    with connect() as con:
        cursor = con.execute("""
            UPDATE profit_rules
            SET min_price = ?, max_price = ?, profit = ?
            WHERE id = ?
        """, (int(minimum), maximum, int(profit), int(rule_id)))
        if cursor.rowcount != 1:
            raise ValueError("قانون موردنظر پیدا نشد.")


def delete_profit_rule(rule_id):
    with connect() as con:
        cursor = con.execute(
            "DELETE FROM profit_rules WHERE id = ?",
            (int(rule_id),)
        )
        if cursor.rowcount != 1:
            raise ValueError("قانون موردنظر پیدا نشد.")



def split_profit_rule(rule_id, split_price, new_profit):
    split_price = int(split_price)
    new_profit = int(new_profit)

    with connect() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("""
            SELECT min_price, max_price, profit
            FROM profit_rules
            WHERE id = ?
        """, (int(rule_id),)).fetchone()

        if not row:
            raise ValueError("قانون موردنظر پیدا نشد.")

        minimum = int(row["min_price"])
        maximum = row["max_price"]

        if split_price <= minimum:
            raise ValueError("مبلغ شروع قانون جدید باید از حداقل بازه بیشتر باشد.")
        if maximum is not None and split_price > int(maximum):
            raise ValueError("مبلغ شروع قانون جدید خارج از بازه انتخاب‌شده است.")

        con.execute("""
            UPDATE profit_rules
            SET max_price = ?
            WHERE id = ?
        """, (split_price - 1, int(rule_id)))

        con.execute("""
            INSERT INTO profit_rules (min_price, max_price, profit)
            VALUES (?, ?, ?)
        """, (split_price, maximum, new_profit))


def merge_delete_profit_rule(rule_id, target_id, new_minimum, new_maximum):
    with connect() as con:
        con.execute("BEGIN IMMEDIATE")

        deleted = con.execute(
            "SELECT id FROM profit_rules WHERE id = ?",
            (int(rule_id),)
        ).fetchone()
        target = con.execute(
            "SELECT id FROM profit_rules WHERE id = ?",
            (int(target_id),)
        ).fetchone()

        if not deleted or not target or int(rule_id) == int(target_id):
            raise ValueError("قانون انتخاب‌شده دیگر معتبر نیست.")

        con.execute("""
            UPDATE profit_rules
            SET min_price = ?, max_price = ?
            WHERE id = ?
        """, (int(new_minimum), new_maximum, int(target_id)))

        con.execute(
            "DELETE FROM profit_rules WHERE id = ?",
            (int(rule_id),)
        )
