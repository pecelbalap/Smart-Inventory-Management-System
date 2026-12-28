from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
from similarity import DUPLICATE_THRESHOLD, SUBSTITUTE_THRESHOLD, find_similar_items

db.init_db()

app = FastAPI(title="Smart Inventory Management System API")
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class SimilarityRequest(BaseModel):
    query: str
    exclude_sku: Optional[str] = None


class RestockRequest(BaseModel):
    sku: str
    qty: int
    query_text: str
    score: float
    status_label: str


class NewItemRequest(BaseModel):
    name: str
    category: str
    specs: str = "-"
    stock: int
    min_stock: int = 5
    matched_sku: str = "-"
    matched_name: str = "-"
    score: float = 0.0
    status_label: str = "Unik"


def with_status(item: dict) -> dict:
    if item["stock"] == 0:
        status = "Habis"
    elif item["stock"] <= item["min_stock"]:
        status = "Menipis"
    else:
        status = "Aman"
    return {**item, "status": status}


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/items")
def get_items(category: Optional[str] = None, status: Optional[str] = None):
    items = [with_status(i) for i in db.fetch_items()]
    if category:
        items = [i for i in items if i["category"] == category]
    if status:
        items = [i for i in items if i["status"] == status]
    summary = {
        "total_sku": len(items),
        "total_units": sum(i["stock"] for i in items),
        "low_count": sum(1 for i in items if i["status"] == "Menipis"),
        "out_count": sum(1 for i in items if i["status"] == "Habis"),
    }
    return {"summary": summary, "items": items}


@app.post("/api/check-similarity")
def check_similarity(req: SimilarityRequest):
    items = db.fetch_items()
    matches = find_similar_items(
        req.query,
        items,
        top_k=5,
        exclude_sku=req.exclude_sku,
        min_score=0.15,
    )
    return {
        "duplicate_threshold": DUPLICATE_THRESHOLD,
        "substitute_threshold": SUBSTITUTE_THRESHOLD,
        "matches": [with_status(m) for m in matches],
    }


@app.post("/api/restock")
def restock(req: RestockRequest):
    items = {i["sku"]: i for i in db.fetch_items()}
    if req.sku not in items:
        raise HTTPException(status_code=404, detail="SKU tidak ditemukan")
    target = items[req.sku]
    db.restock_item(req.sku, req.qty)
    db.log_similarity(
        action_type="Input/Restock",
        query_text=req.query_text,
        matched_sku=target["sku"],
        matched_name=target["name"],
        score=req.score,
        status_label=req.status_label,
        decision=f"Gabung ke {target['sku']} (+{req.qty})",
    )
    return {"message": f"Stok {target['sku']} bertambah +{req.qty}"}


@app.post("/api/items/new")
def create_new_item(req: NewItemRequest):
    new_sku = db.generate_next_sku(req.category)
    db.add_item(new_sku, req.name, req.category, req.specs, req.stock, req.min_stock)
    db.log_similarity(
        action_type="Input/Restock",
        query_text=req.name,
        matched_sku=req.matched_sku,
        matched_name=req.matched_name,
        score=req.score,
        status_label=req.status_label,
        decision=f"Buat SKU baru ({new_sku})",
    )
    return {"message": f"SKU baru {new_sku} berhasil dibuat", "sku": new_sku}


@app.get("/api/search")
def search_items(q: str, save_log: bool = False):
    items = db.fetch_items()
    results = [with_status(r) for r in find_similar_items(q, items, top_k=10, min_score=0.05)]
    enriched = []
    for r in results:
        subs = []
        if r["stock"] == 0:
            sub_query = f"{r['name']} {r['category']} {r['specs']}"
            subs = [
                with_status(s)
                for s in find_similar_items(sub_query, items, top_k=10, exclude_sku=r["sku"], min_score=0.10)
                if s["stock"] > 0
            ][:3]
        enriched.append({**r, "substitutes": subs})

    if save_log and results:
        top = results[0]
        db.log_similarity(
            action_type="Pencarian",
            query_text=q,
            matched_sku=top["sku"],
            matched_name=top["name"],
            score=top["score"],
            status_label=top["label"],
            decision="Pencarian manual",
        )
    return {"results": enriched}


@app.get("/api/logs")
def get_logs():
    return {"logs": db.fetch_logs(limit=100)}