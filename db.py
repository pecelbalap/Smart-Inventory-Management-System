import sqlite3
from datetime import datetime
from typing import List, Dict, Any

DB_PATH = "inventory.db"

SEED_ITEMS = [
    ("ELK-001", "Kabel USB-C 1m Fast Charging", "Kabel & Charger", "USB Type-C ke USB-A, 3A, nylon braided, panjang 1 meter", 18, 10),
    ("ELK-002", "USB Type C Cable 1 Meter Braided", "Kabel & Charger", "Kabel data type c 1m support fast charge 60W", 4, 10),
    ("ELK-003", "Kabel USB-C ke USB-C 2m 100W", "Kabel & Charger", "Kabel charger PD 100W panjang 2 meter untuk laptop dan HP", 0, 5),
    ("ELK-004", "Adaptor Charger USB-C 20W PD", "Kabel & Charger", "Kepala charger fast charging 20W single port type-c", 22, 8),
    ("ELK-005", "Charger Kepala 30W Dual Port GaN", "Kabel & Charger", "Adapter GaN 30W port USB-C dan USB-A travel plug", 6, 8),
    ("ELK-006", "Kabel HDMI 2.0 2 Meter 4K", "Kabel & Display", "Kabel video HDMI 2.0 support 4K 60Hz panjang 2m", 15, 5),
    ("ELK-007", "Kabel DisplayPort ke HDMI 1.8m", "Kabel & Display", "Konverter kabel DP ke HDMI full HD 1.8 meter", 3, 5),
    ("ELK-008", "Adapter Hub USB-C 5 in 1", "Aksesoris Laptop", "Dongle type c ke HDMI, 3x USB 3.0, SD Card reader", 0, 4),
    ("ELK-009", "Mouse Wireless Silent Click Hitam", "Peripheral", "Mouse nirkabel 2.4GHz DPI 1600 baterai AA silent", 14, 6),
    ("ELK-010", "Mouse Bluetooth Ergonomis Silent", "Peripheral", "Wireless mouse bluetooth dual mode rechargeable hitam", 5, 6),
    ("ELK-011", "Keyboard Mekanikal TKL Blue Switch", "Peripheral", "Keyboard gaming kabel USB layout TKL 87 tombol RGB", 7, 4),
    ("ELK-012", "Keyboard Wireless Slim Office", "Peripheral", "Keyboard nirkabel tipis 2.4GHz full size hemat baterai", 0, 4),
    ("ELK-013", "Flashdisk USB 3.0 64GB Metal", "Penyimpanan", "USB flash drive 64 GB kecepatan baca 100MB/s tahan air", 25, 10),
    ("ELK-014", "Flashdisk Type-C Dual Drive 64GB", "Penyimpanan", "Flash drive OTG 64GB port USB-C dan USB-A 3.2", 9, 8),
    ("ELK-015", "SSD Eksternal Portable 512GB USB-C", "Penyimpanan", "Solid state drive eksternal 512GB read 1050MB/s ringkas", 2, 3),
    ("ELK-016", "Power Bank 10000mAh PD 20W", "Kabel & Charger", "Baterai cadangan 10.000 mAh fast charging slim USB-C", 11, 5),
    ("ELK-017", "Powerbank 20000mAh Fast Charge", "Kabel & Charger", "Power bank kapasitas besar 20000mAh dual output 22.5W", 0, 4),
    ("ELK-018", "Headset Gaming Over-Ear 3.5mm", "Audio", "Headphone kabel jack 3.5mm dengan mic noise cancelling", 8, 5),
    ("ELK-019", "TWS Earbuds Bluetooth 5.3 ANC", "Audio", "Earphone wireless bluetooth baterai 24 jam casing USB-C", 3, 5),
    ("ELK-020", "Stand Laptop Aluminium Lipat", "Aksesoris Laptop", "Dudukan laptop adjustable bahan aluminium portable ringan", 12, 5),
]


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            specs TEXT NOT NULL,
            stock INTEGER NOT NULL DEFAULT 0,
            min_stock INTEGER NOT NULL DEFAULT 5,
            updated_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS similarity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            action_type TEXT NOT NULL,
            query_text TEXT NOT NULL,
            matched_sku TEXT,
            matched_name TEXT,
            score REAL NOT NULL,
            status_label TEXT NOT NULL,
            decision TEXT
        )
        """
    )

    cur.execute("SELECT COUNT(*) FROM items")
    if cur.fetchone()[0] == 0:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.executemany(
            """
            INSERT INTO items (sku, name, category, specs, stock, min_stock, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [(s, n, c, sp, st, ms, now) for (s, n, c, sp, st, ms) in SEED_ITEMS],
        )
    conn.commit()
    conn.close()


def fetch_items() -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM items ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_item(sku: str, name: str, category: str, specs: str, stock: int, min_stock: int) -> None:
    conn = get_conn()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        INSERT INTO items (sku, name, category, specs, stock, min_stock, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (sku.strip().upper(), name.strip(), category.strip(), specs.strip(), int(stock), int(min_stock), now),
    )
    conn.commit()
    conn.close()


def restock_item(sku: str, qty_add: int) -> None:
    conn = get_conn()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        UPDATE items
        SET stock = stock + ?, updated_at = ?
        WHERE sku = ?
        """,
        (int(qty_add), now, sku),
    )
    conn.commit()
    conn.close()


def generate_next_sku(category: str) -> str:
    prefix_map = {
        "Kabel & Charger": "ELK",
        "Kabel & Display": "DSP",
        "Aksesoris Laptop": "ACC",
        "Peripheral": "PRH",
        "Penyimpanan": "STR",
        "Audio": "AUD",
    }
    prefix = prefix_map.get(category, "INV")
    items = fetch_items()
    existing_nums = []
    for item in items:
        if item["sku"].startswith(prefix + "-"):
            parts = item["sku"].split("-")
            if len(parts) == 2 and parts[1].isdigit():
                existing_nums.append(int(parts[1]))
    next_num = max(existing_nums, default=0) + 1
    return f"{prefix}-{next_num:03d}"


def log_similarity(
    action_type: str,
    query_text: str,
    matched_sku: str,
    matched_name: str,
    score: float,
    status_label: str,
    decision: str,
) -> None:
    conn = get_conn()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """
        INSERT INTO similarity_logs
        (timestamp, action_type, query_text, matched_sku, matched_name, score, status_label, decision)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (now, action_type, query_text, matched_sku, matched_name, float(score), status_label, decision),
    )
    conn.commit()
    conn.close()


def fetch_logs(limit: int = 100) -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM similarity_logs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]