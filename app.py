import pandas as pd
import streamlit as st

import db
from similarity import (
    DUPLICATE_THRESHOLD,
    SUBSTITUTE_THRESHOLD,
    find_similar_items,
)

st.set_page_config(
    page_title="Smart Inventory Management System",
    page_icon="📦",
    layout="wide",
)

db.init_db()


def stock_status(stock: int, min_stock: int) -> str:
    if stock == 0:
        return "Habis"
    if stock <= min_stock:
        return "Menipis"
    return "Aman"


def render_dashboard():
    st.subheader("Dashboard Stok Inventori")
    items = db.fetch_items()
    if not items:
        st.info("Belum ada data barang.")
        return

    df = pd.DataFrame(items)
    df["Status"] = df.apply(lambda r: stock_status(r["stock"], r["min_stock"]), axis=1)

    total_sku = len(df)
    total_units = int(df["stock"].sum())
    low_count = int((df["Status"] == "Menipis").sum())
    out_count = int((df["Status"] == "Habis").sum())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total SKU", total_sku)
    c2.metric("Total Unit", total_units)
    c3.metric("Stok Menipis", low_count)
    c4.metric("Stok Habis", out_count)

    filter_col1, filter_col2 = st.columns([1, 1])
    with filter_col1:
        cat_filter = st.multiselect(
            "Filter Kategori",
            options=sorted(df["category"].unique().tolist()),
            default=[],
        )
    with filter_col2:
        status_filter = st.multiselect(
            "Filter Status",
            options=["Aman", "Menipis", "Habis"],
            default=[],
        )

    if cat_filter:
        df = df[df["category"].isin(cat_filter)]
    if status_filter:
        df = df[df["Status"].isin(status_filter)]

    display_df = df[["sku", "name", "category", "specs", "stock", "min_stock", "Status", "updated_at"]].rename(
        columns={
            "sku": "SKU",
            "name": "Nama Barang",
            "category": "Kategori",
            "specs": "Spesifikasi",
            "stock": "Stok",
            "min_stock": "Min. Stok",
            "updated_at": "Diperbarui",
        }
    )

    def color_status(val: str) -> str:
        if val == "Habis":
            return "background-color: #fee2e2; color: #991b1b; font-weight: 600;"
        if val == "Menipis":
            return "background-color: #fef3c7; color: #92400e; font-weight: 600;"
        return "background-color: #dcfce7; color: #166534; font-weight: 600;"

    st.dataframe(
        display_df.style.map(color_status, subset=["Status"]),
        use_container_width=True,
        hide_index=True,
    )


def render_add_restock():
    st.subheader("Tambah / Restock Barang (Live Duplicate Detection)")
    st.caption(
        f"Ambang batas: **≥ {int(DUPLICATE_THRESHOLD*100)}%** = Peringatan Duplikat | "
        f"**{int(SUBSTITUTE_THRESHOLD*100)}% – {int((DUPLICATE_THRESHOLD-0.01)*100)}%** = Mirip / Kandidat Substitusi"
    )

    items = db.fetch_items()
    categories = [
        "Kabel & Charger",
        "Kabel & Display",
        "Aksesoris Laptop",
        "Peripheral",
        "Penyimpanan",
        "Audio",
    ]

    col_form, col_live = st.columns([1.05, 1])

    with col_form:
        name = st.text_input("Nama Barang", placeholder="Contoh: USB Type C Cable 1 Meter")
        category = st.selectbox("Kategori", categories)
        specs = st.text_area(
            "Spesifikasi / Deskripsi Singkat",
            placeholder="Contoh: Kabel charger type c 1m fast charging 60W",
            height=90,
        )
        c_s1, c_s2 = st.columns(2)
        with c_s1:
            qty = st.number_input("Jumlah Stok Masuk", min_value=1, value=10, step=1)
        with c_s2:
            min_stock = st.number_input("Minimum Stok (untuk SKU baru)", min_value=1, value=5, step=1)

    query_text = f"{name} {category} {specs}".strip()
    matches = []
    if name.strip():
        matches = find_similar_items(query_text, items, top_k=5, min_score=0.15)

    with col_live:
        st.markdown("##### Hasil Cek Kemiripan Real-Time")
        if not name.strip():
            st.info("Ketik **Nama Barang** untuk melihat skor kemiripan secara langsung.")
        elif not matches:
            st.success("Tidak ditemukan barang serupa di database.")
        else:
            top = matches[0]
            if top["score"] >= DUPLICATE_THRESHOLD:
                st.error(
                    f"⚠️ **Peringatan Duplikat!** Mirip dengan **{top['sku']} - {top['name']}** ({top['score_pct']}%)."
                )
            elif top["score"] >= SUBSTITUTE_THRESHOLD:
                st.warning(
                    f"🔎 **Ada Barang Serupa / Substitusi:** **{top['sku']} - {top['name']}** ({top['score_pct']}%)."
                )
            else:
                st.success(f"Aman. Kemiripan tertinggi hanya **{top['score_pct']}%**.")

            for m in matches:
                st.progress(
                    min(1.0, m["score"]),
                    text=f"{m['sku']} | {m['name']} — **{m['score_pct']}%** ({m['label']}, Stok: {m['stock']})",
                )

    st.divider()
    st.markdown("##### Keputusan Penyimpanan")

    if matches:
        target_options = [f"{m['sku']} — {m['name']} ({m['score_pct']}%)" for m in matches]
        selected_label = st.selectbox("Pilih SKU untuk digabungkan (Restock):", target_options)
        selected_sku = selected_label.split(" — ")[0]
        selected_match = next(m for m in matches if m["sku"] == selected_sku)

        b1, b2 = st.columns(2)
        with b1:
            if st.button("🔁 Gabungkan ke Stok yang Ada (Restock)", type="primary", use_container_width=True):
                db.restock_item(selected_sku, qty)
                db.log_similarity(
                    action_type="Input/Restock",
                    query_text=name.strip(),
                    matched_sku=selected_match["sku"],
                    matched_name=selected_match["name"],
                    score=selected_match["score"],
                    status_label=selected_match["label"],
                    decision=f"Gabung ke {selected_match['sku']} (+{qty})",
                )
                st.success(f"Berhasil menambahkan **+{qty}** ke **{selected_match['sku']} - {selected_match['name']}**.")
                st.rerun()
        with b2:
            if st.button("➕ Tetap Buat SKU Baru", use_container_width=True, disabled=not name.strip()):
                new_sku = db.generate_next_sku(category)
                db.add_item(new_sku, name, category, specs or "-", qty, min_stock)
                top = matches[0]
                db.log_similarity(
                    action_type="Input/Restock",
                    query_text=name.strip(),
                    matched_sku=top["sku"],
                    matched_name=top["name"],
                    score=top["score"],
                    status_label=top["label"],
                    decision=f"Buat SKU baru ({new_sku})",
                )
                st.success(f"SKU baru **{new_sku}** berhasil ditambahkan.")
                st.rerun()
    else:
        if st.button("➕ Simpan sebagai SKU Baru", type="primary", disabled=not name.strip()):
            new_sku = db.generate_next_sku(category)
            db.add_item(new_sku, name, category, specs or "-", qty, min_stock)
            db.log_similarity(
                action_type="Input/Restock",
                query_text=name.strip(),
                matched_sku="-",
                matched_name="-",
                score=0.0,
                status_label="Unik",
                decision=f"Buat SKU baru ({new_sku})",
            )
            st.success(f"SKU baru **{new_sku}** berhasil ditambahkan.")
            st.rerun()


def render_search_substitute():
    st.subheader("Pencarian Cerdas & Rekomendasi Substitusi")
    items = db.fetch_items()

    query = st.text_input(
        "Cari barang (nama, kategori, atau spesifikasi)",
        placeholder="Contoh: kabel charger type c fast charging",
    )

    if query.strip():
        results = find_similar_items(query, items, top_k=10, min_score=0.05)
        if not results:
            st.info("Tidak ada barang yang cocok.")
            return

        if st.button("💾 Catat Pencarian Ini ke Log Evaluasi"):
            top = results[0]
            db.log_similarity(
                action_type="Pencarian",
                query_text=query.strip(),
                matched_sku=top["sku"],
                matched_name=top["name"],
                score=top["score"],
                status_label=top["label"],
                decision="Pencarian manual",
            )
            st.toast("Tercatat ke log evaluasi.")

        for r in results:
            status = stock_status(r["stock"], r["min_stock"])
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                with c1:
                    st.markdown(f"**{r['sku']} — {r['name']}**")
                    st.caption(f"Kategori: {r['category']} | Spesifikasi: {r['specs']}")
                with c2:
                    st.metric("Kemiripan", f"{r['score_pct']}%")
                    st.write(f"Stok: **{r['stock']}** ({status})")

                if r["stock"] == 0:
                    st.error("Stok habis! Berikut Top-3 rekomendasi substitusi yang tersedia:")
                    sub_query = f"{r['name']} {r['category']} {r['specs']}"
                    subs = [
                        s
                        for s in find_similar_items(
                            sub_query, items, top_k=10, exclude_sku=r["sku"], min_score=0.10
                        )
                        if s["stock"] > 0
                    ][:3]
                    if subs:
                        for s in subs:
                            st.write(
                                f"- **{s['sku']} — {s['name']}** | Kemiripan: **{s['score_pct']}%** | Stok: **{s['stock']}**"
                            )
                    else:
                        st.info("Belum ada alternatif tersedia dengan stok > 0.")


def render_logs():
    st.subheader("Evaluasi & Log Pengecekan Kemiripan")
    logs = db.fetch_logs()
    if not logs:
        st.info("Belum ada riwayat log. Lakukan input barang atau simpan hasil pencarian untuk mengisi log.")
        return

    df = pd.DataFrame(logs)
    df["score_pct"] = (df["score"] * 100).round(1).astype(str) + "%"
    display_df = df[
        [
            "timestamp",
            "action_type",
            "query_text",
            "matched_sku",
            "matched_name",
            "score_pct",
            "status_label",
            "decision",
        ]
    ].rename(
        columns={
            "timestamp": "Waktu",
            "action_type": "Aktivitas",
            "query_text": "Input / Kueri",
            "matched_sku": "SKU Terdekat",
            "matched_name": "Barang Terdekat",
            "score_pct": "Skor",
            "status_label": "Kategori Skor",
            "decision": "Keputusan",
        }
    )
    st.dataframe(display_df, use_container_width=True, hide_index=True)


def main():
    st.title("Smart Inventory Management System")
    st.caption("Deteksi Duplikat, Pencarian Cerdas, dan Rekomendasi Substitusi berbasis **Cosine Similarity (TF-IDF)**")

    tabs = st.tabs(
        [
            "📊 Dashboard Stok",
            "➕ Tambah / Restock",
            "🔎 Pencarian & Substitusi",
            "🧾 Log Evaluasi",
        ]
    )
    with tabs[0]:
        render_dashboard()
    with tabs[1]:
        render_add_restock()
    with tabs[2]:
        render_search_substitute()
    with tabs[3]:
        render_logs()


if __name__ == "__main__":
    main()
    