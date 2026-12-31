from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
from similarity import find_similar_items

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Smart Inventory Management System", version="2.0.0")

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class RestockInput(BaseModel):
    name: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    specs: str = ""
    qty: int = Field(..., ge=1)
    min_stock: int = Field(5, ge=1)
    target_sku: Optional[str] = None


class LogSearchInput(BaseModel):
    query: str = Field(..., min_length=1)
    matched_sku: Optional[str] = None
    score: float = 0.0
    decision: str = "Pencarian"


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()


@app.get("/")
def serve_index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="static/index.html not found")
    return FileResponse(index_file)


@app.get("/api/items")
def get_items(category: Optional[str] = None, status: Optional[str] = None):
    items = db.list_items(category=category, status=status)
    all_items = db.list_items()
    total_sku = len(all_items)
    total_units = sum(int(i["stock"]) for i in all_items)
    low_stock = sum(1 for i in all_items if i["status"] == "Menipis")
    out_of_stock = sum(1 for i in all_items if i["status"] == "Habis")

    return {
        "summary": {
            "total_sku": total_sku,
            "total_units": total_units,
            "low_stock": low_stock,
            "out_of_stock": out_of_stock,
        },
        "items": items,
    }


@app.get("/api/check-duplicate")
def check_duplicate(
    name: str = Query(..., min_length=1),
    category: str = "",
    specs: str = "",
    top_k: int = 5,
):
    items = db.list_items()
    query_text = " ".join(part for part in [name, category, specs] if part).strip()
    matches = find_similar_items(query_text, items, top_k=top_k)
    top_score = matches[0]["score"] if matches else 0.0

    if top_score >= 0.75:
        alert_level = "err"
        alert_text = f"Duplikat tinggi ({top_score * 100:.1f}%) terdeteksi dengan {matches[0]['sku']}. Disarankan gabungkan stok."
    elif top_score >= 0.45:
        alert_level = "warn"
        alert_text = f"Kemiripan sedang ({top_score * 100:.1f}%) dengan {matches[0]['sku']}. Pertimbangkan substitusi atau cek spesifikasi."
    else:
        alert_level = "neutral"
        alert_text = "Tidak ada duplikat dekat. Aman untuk membuat SKU baru."

    return {
        "alert_level": alert_level,
        "alert_text": alert_text,
        "top_score": top_score,
        "matches": matches,
    }


@app.post("/api/restock/merge")
def merge_stock(payload: RestockInput):
    if not payload.target_sku:
        raise HTTPException(status_code=400, detail="target_sku wajib diisi untuk penggabungan.")
    updated = db.merge_item_stock(payload.target_sku, payload.qty, payload.min_stock)
    if not updated:
        raise HTTPException(status_code=404, detail="SKU target tidak ditemukan.")

    db.add_log(
        action_type="RESTOCK_MERGE",
        query_text=payload.name,
        matched_sku=updated["sku"],
        score=1.0,
        decision=f"+{payload.qty} unit digabung",
    )
    return {"status": "ok", "item": updated}


@app.post("/api/restock/new")
def create_new_sku(payload: RestockInput):
    created = db.create_item(
        name=payload.name,
        category=payload.category,
        specs=payload.specs,
        stock=payload.qty,
        min_stock=payload.min_stock,
    )
    db.add_log(
        action_type="NEW_SKU",
        query_text=payload.name,
        matched_sku=created["sku"],
        score=0.0,
        decision="SKU baru dibuat",
    )
    return {"status": "ok", "item": created}


@app.get("/api/search")
def search_items(q: str = Query(..., min_length=1), top_k: int = 8):
    items = db.list_items()
    results = find_similar_items(q, items, top_k=top_k)
    alternatives = [i for i in items if i["stock"] > 0]
    for r in results:
        if r["stock"] <= 0:
            alt = find_similar_items(f"{r['name']} {r['category']} {r['specs']}", alternatives, top_k=2)
            r["substitutes"] = alt
        else:
            r["substitutes"] = []
    return {"query": q, "results": results}


@app.post("/api/logs")
def save_log(payload: LogSearchInput):
    db.add_log(
        action_type="SEARCH_EVAL",
        query_text=payload.query,
        matched_sku=payload.matched_sku,
        score=payload.score,
        decision=payload.decision,
    )
    return {"status": "ok"}


@app.get("/api/logs")
def get_logs(limit: int = 50):
    return {"logs": db.list_logs(limit=limit)}
