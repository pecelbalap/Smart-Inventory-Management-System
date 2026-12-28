const titles = {
  dashboard: "Dashboard Stok Inventori",
  restock: "Tambah / Restock Barang",
  search: "Pencarian Cerdas & Substitusi",
  logs: "Evaluasi & Log Kemiripan",
};

let currentMatches = [];
let selectedSku = null;

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    btn.classList.add("active");
    const tab = btn.dataset.tab;
    document.getElementById(`tab-${tab}`).classList.add("active");
    document.getElementById("pageTitle").textContent = titles[tab];
    if (tab === "dashboard") loadDashboard();
    if (tab === "logs") loadLogs();
  });
});

async function loadDashboard() {
  const cat = document.getElementById("filterCategory").value;
  const st = document.getElementById("filterStatus").value;
  const params = new URLSearchParams();
  if (cat) params.set("category", cat);
  if (st) params.set("status", st);

  const res = await fetch(`/api/items?${params.toString()}`);
  const data = await res.json();
  const s = data.summary;

  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi"><span>Total SKU</span><strong>${s.total_sku}</strong></div>
    <div class="kpi"><span>Total Unit</span><strong>${s.total_units}</strong></div>
    <div class="kpi"><span>Stok Menipis</span><strong>${s.low_count}</strong></div>
    <div class="kpi"><span>Stok Habis</span><strong>${s.out_count}</strong></div>
  `;

  document.getElementById("itemsBody").innerHTML = data.items.map((i) => `
    <tr>
      <td><strong>${i.sku}</strong></td>
      <td>${i.name}</td>
      <td>${i.category}</td>
      <td>${i.stock}</td>
      <td>${i.min_stock}</td>
      <td><span class="badge ${i.status}">${i.status}</span></td>
      <td>${i.updated_at}</td>
    </tr>
  `).join("");
  renderDonut(data.items);
}

document.getElementById("filterCategory").addEventListener("change", loadDashboard);
document.getElementById("filterStatus").addEventListener("change", loadDashboard);

async function checkLiveSimilarity() {
  const name = document.getElementById("inName").value.trim();
  const category = document.getElementById("inCategory").value;
  const specs = document.getElementById("inSpecs").value.trim();
  const alertEl = document.getElementById("liveAlert");
  const listEl = document.getElementById("matchList");
  const btnMerge = document.getElementById("btnMerge");
  const btnNew = document.getElementById("btnNewSku");

  btnNew.disabled = !name;
  if (!name) {
    alertEl.className = "alert neutral";
    alertEl.textContent = "Ketik nama barang untuk mengecek kemiripan.";
    listEl.innerHTML = "";
    btnMerge.disabled = true;
    return;
  }

  const res = await fetch("/api/check-similarity", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query: `${name} ${category} ${specs}` }),
  });
  const data = await res.json();
  currentMatches = data.matches || [];

  if (!currentMatches.length) {
    alertEl.className = "alert neutral";
    alertEl.textContent = "Tidak ada kandidat serupa di database.";
    listEl.innerHTML = "";
    selectedSku = null;
    btnMerge.disabled = true;
    return;
  }

  selectedSku = currentMatches[0].sku;
  btnMerge.disabled = false;
  const top = currentMatches[0];
  if (top.score >= data.duplicate_threshold) {
    alertEl.className = "alert err";
    alertEl.textContent = `Peringatan Duplikat! Mirip dengan ${top.sku} - ${top.name} (${top.score_pct}%).`;
  } else if (top.score >= data.substitute_threshold) {
    alertEl.className = "alert warn";
    alertEl.textContent = `Kandidat Substitusi: ${top.sku} - ${top.name} (${top.score_pct}%).`;
  } else {
    alertEl.className = "alert neutral";
    alertEl.textContent = `Kemiripan tertinggi ${top.score_pct}% (aman dibuat SKU baru).`;
  }

  listEl.innerHTML = currentMatches.map((m) => `
    <div class="match-item ${m.sku === selectedSku ? "selected" : ""}" onclick="selectMatch('${m.sku}')">
      <div><strong>${m.sku}</strong> — ${m.name} <span>(${m.score_pct}%)</span></div>
      <small style="color:#93a4c3">${m.label} • Stok: ${m.stock}</small>
      <div class="bar"><i style="width:${Math.min(100, m.score_pct)}%"></i></div>
    </div>
  `).join("");
}

window.selectMatch = (sku) => {
  selectedSku = sku;
  checkLiveSimilarity();
};

["inName", "inCategory", "inSpecs"].forEach((id) => {
  document.getElementById(id).addEventListener("input", checkLiveSimilarity);
  document.getElementById(id).addEventListener("change", checkLiveSimilarity);
});

document.getElementById("btnMerge").addEventListener("click", async () => {
  const match = currentMatches.find((m) => m.sku === selectedSku);
  if (!match) return;
  const qty = Number(document.getElementById("inQty").value || 1);
  const queryText = document.getElementById("inName").value.trim();
  const res = await fetch("/api/restock", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sku: match.sku, qty, query_text: queryText, score: match.score, status_label: match.label }),
  });
  const data = await res.json();
  document.getElementById("restockMsg").textContent = data.message;
  checkLiveSimilarity();
});

document.getElementById("btnNewSku").addEventListener("click", async () => {
  const top = currentMatches[0] || {};
  const res = await fetch("/api/items/new", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: document.getElementById("inName").value.trim(),
      category: document.getElementById("inCategory").value,
      specs: document.getElementById("inSpecs").value.trim() || "-",
      stock: Number(document.getElementById("inQty").value || 1),
      min_stock: Number(document.getElementById("inMin").value || 5),
      matched_sku: top.sku || "-",
      matched_name: top.name || "-",
      score: top.score || 0,
      status_label: top.label || "Unik",
    }),
  });
  const data = await res.json();
  document.getElementById("restockMsg").textContent = data.message;
  checkLiveSimilarity();
});

async function runSearch(saveLog = false) {
  const q = document.getElementById("searchInput").value.trim();
  if (!q) return;
  const res = await fetch(`/api/search?q=${encodeURIComponent(q)}&save_log=${saveLog}`);
  const data = await res.json();
  document.getElementById("searchResults").innerHTML = data.results.map((r) => `
    <div class="card" style="margin-bottom:12px">
      <div style="display:flex;justify-content:space-between;gap:12px">
        <div>
          <strong>${r.sku} — ${r.name}</strong>
          <div class="muted">${r.category} • ${r.specs}</div>
        </div>
        <div style="text-align:right">
          <strong>${r.score_pct}%</strong>
          <div><span class="badge ${r.status}">${r.status} (${r.stock})</span></div>
        </div>
      </div>
      ${r.substitutes.length ? `
        <div class="alert warn" style="margin-top:12px;margin-bottom:0">
          <strong>Stok habis! Top-3 Substitusi:</strong>
          <ul style="margin:6px 0 0;padding-left:18px">
            ${r.substitutes.map((s) => `<li>${s.sku} — ${s.name} (${s.score_pct}%, stok ${s.stock})</li>`).join("")}
          </ul>
        </div>
      ` : ""}
    </div>
  `).join("");
  if (saveLog) alert("Tersimpan ke Log Evaluasi.");
}

document.getElementById("btnSearch").addEventListener("click", () => runSearch(false));
document.getElementById("btnSaveLog").addEventListener("click", () => runSearch(true));

async function loadLogs() {
  const res = await fetch("/api/logs");
  const data = await res.json();
  document.getElementById("logsBody").innerHTML = data.logs.map((l) => `
    <tr>
      <td>${l.timestamp}</td>
      <td>${l.action_type}</td>
      <td>${l.query_text}</td>
      <td>${l.matched_sku || "-"}</td>
      <td>${(l.score * 100).toFixed(1)}%</td>
      <td>${l.decision || "-"}</td>
    </tr>
  `).join("");
}

loadDashboard();
const btnTheme = document.getElementById("btnTheme");
const savedTheme = localStorage.getItem("smartinv_theme") || "dark";
if (savedTheme === "light") {
  document.body.classList.add("light");
  btnTheme.textContent = "Dark Mode";
}

btnTheme.addEventListener("click", () => {
  const isLight = document.body.classList.toggle("light");
  localStorage.setItem("smartinv_theme", isLight ? "light" : "dark");
  btnTheme.textContent = isLight ? "Dark Mode" : "Light Mode";
});

function renderDonut(items) {
  const r = 50;
  const circ = 2 * Math.PI * r;
  const total = items.length || 1;
  const aman = items.filter((i) => i.status === "Aman").length;
  const menipis = items.filter((i) => i.status === "Menipis").length;
  const habis = items.filter((i) => i.status === "Habis").length;

  const segAman = document.getElementById("segAman");
  const segMenipis = document.getElementById("segMenipis");
  const segHabis = document.getElementById("segHabis");

  const lenAman = (aman / total) * circ;
  const lenMenipis = (menipis / total) * circ;
  const lenHabis = (habis / total) * circ;

  segAman.setAttribute("stroke-dasharray", `${lenAman} ${circ}`);
  segAman.setAttribute("stroke-dashoffset", "0");

  segMenipis.setAttribute("stroke-dasharray", `${lenMenipis} ${circ}`);
  segMenipis.setAttribute("stroke-dashoffset", `${-lenAman}`);

  segHabis.setAttribute("stroke-dasharray", `${lenHabis} ${circ}`);
  segHabis.setAttribute("stroke-dashoffset", `${-(lenAman + lenMenipis)}`);

  document.getElementById("donutTotal").textContent = String(items.length);
  document.getElementById("donutLegend").innerHTML = `
    <div class="legend-row"><span><i class="legend-dot" style="background:#22c55e"></i>Aman</span><strong>${aman}</strong></div>
    <div class="legend-row"><span><i class="legend-dot" style="background:#f59e0b"></i>Menipis</span><strong>${menipis}</strong></div>
    <div class="legend-row"><span><i class="legend-dot" style="background:#ef4444"></i>Habis</span><strong>${habis}</strong></div>
  `;
}
