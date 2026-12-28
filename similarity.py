import re
from typing import List, Dict, Any
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DUPLICATE_THRESHOLD = 0.75
SUBSTITUTE_THRESHOLD = 0.45


def normalize_text(text: str) -> str:
    """Normalisasi ringan agar variasi penulisan (mis. '1 meter' vs '1m', 'usb-c' vs 'type c') lebih konsisten."""
    t = text.lower().strip()
    replacements = [
        (r"type[\s\-]*c", "usbc"),
        (r"usb[\s\-]*c", "usbc"),
        (r"(\d+)\s*meter", r"\1m"),
        (r"power\s*bank", "powerbank"),
        (r"flash\s*drive", "flashdisk"),
        (r"fast\s*charg(e|ing)", "fastcharge"),
    ]
    for pattern, repl in replacements:
        t = re.sub(pattern, repl, t)
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def build_item_document(item: Dict[str, Any]) -> str:
    return normalize_text(f"{item['name']} {item['name']} {item['category']} {item['specs']}")


def classify_score(score: float) -> str:
    if score >= DUPLICATE_THRESHOLD:
        return "Duplikat Tinggi"
    if score >= SUBSTITUTE_THRESHOLD:
        return "Kandidat Substitusi"
    return "Rendah"


def find_similar_items(
    query_text: str,
    items: List[Dict[str, Any]],
    top_k: int = 5,
    exclude_sku: str = None,
    min_score: float = 0.0,
) -> List[Dict[str, Any]]:
    if not query_text.strip() or not items:
        return []

    filtered_items = [i for i in items if i["sku"] != exclude_sku]
    if not filtered_items:
        return []

    corpus = [build_item_document(i) for i in filtered_items]
    query_norm = normalize_text(query_text)

    # Gabungkan word n-gram (1-2) dan char n-gram untuk menangkap variasi ejaan/singkatan
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
    tfidf_matrix = vectorizer.fit_transform(corpus + [query_norm])

    item_vectors = tfidf_matrix[:-1]
    query_vector = tfidf_matrix[-1]
    scores = cosine_similarity(query_vector, item_vectors).flatten()

    results = []
    for item, score in zip(filtered_items, scores):
        score_f = float(score)
        if score_f >= min_score:
            entry = dict(item)
            entry["score"] = score_f
            entry["score_pct"] = round(score_f * 100, 1)
            entry["label"] = classify_score(score_f)
            results.append(entry)

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:top_k]