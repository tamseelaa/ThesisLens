(() => {
  const form = document.getElementById("search-form");
  const queryInput = document.getElementById("query-input");
  const yearFromEl = document.getElementById("filter-year-from");
  const yearToEl = document.getElementById("filter-year-to");
  const langEl = document.getElementById("filter-language");
  const clusterEl = document.getElementById("filter-cluster");
  const resetBtn = document.getElementById("reset-filters-btn");
  const resultsList = document.getElementById("results-list");
  const resultsMeta = document.getElementById("results-meta");

  const modal = document.getElementById("thesis-modal");
  const modalClose = document.getElementById("modal-close");

  let lastQueryPoint = null;
  let lastMatchedIds = [];
  let clustersLoaded = false;

  function getFilters() {
    return {
      year_from: yearFromEl.value || "",
      year_to: yearToEl.value || "",
      language: langEl.value || "all",
      cluster_id: clusterEl.value || "all",
    };
  }

  async function loadMap() {
    const f = getFilters();
    const params = new URLSearchParams(f);
    const resp = await fetch(`/api/map?${params.toString()}`);
    const data = await resp.json();

    if (!clustersLoaded && data.clusters) {
      for (const c of data.clusters) {
        const opt = document.createElement("option");
        opt.value = String(c.cluster_id);
        opt.textContent = `${c.cluster_label} (${c.count})`;
        clusterEl.appendChild(opt);
      }
      clustersLoaded = true;
    }

    window.ThesisMap.render(data.points || [], lastQueryPoint, lastMatchedIds);
  }

  async function runSearch(e) {
    if (e) e.preventDefault();
    const query = queryInput.value.trim();
    if (!query) return;

    resultsMeta.textContent = "Searching…";
    resultsList.innerHTML = `
      <div class="skeleton-card"><div class="skeleton-line w-80"></div><div class="skeleton-line w-50"></div><div class="skeleton-line w-95"></div></div>
      <div class="skeleton-card"><div class="skeleton-line w-80"></div><div class="skeleton-line w-50"></div><div class="skeleton-line w-95"></div></div>
    `;

    const payload = { query, top_k: 10, ...getFilters() };
    const resp = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!resp.ok) {
      resultsMeta.textContent = "Error";
      resultsList.innerHTML = `<div class="empty-state">${data.error || "Search failed."}</div>`;
      return;
    }

    lastQueryPoint = data.query_point || null;
    lastMatchedIds = (data.results || []).map((r) => r.thesis_id);
    await loadMap();

    resultsMeta.textContent = `${data.count} matches`;
    if (!data.results || !data.results.length) {
      resultsList.innerHTML = '<div class="empty-state">No matching theses found for these filters.</div>';
      return;
    }

    resultsList.innerHTML = "";
    const topItem = data.results[0];
    if (topItem && topItem.similarity < 0.83 && !topItem.fts_matched) {
      const warn = document.createElement("div");
      warn.className = "low-sim-banner";
      warn.textContent = "Low similarity under current filters — try clicking 'Reset filters' or broadening your query.";
      resultsList.appendChild(warn);
    }
    for (const item of data.results) {
      const card = document.createElement("article");
      card.className = "thesis-card";
      const snippet = (item.abstract || "").slice(0, 220) + ((item.abstract || "").length > 220 ? "…" : "");
      card.innerHTML = `
        <h3 class="thesis-title">${escapeHtml(item.title)}</h3>
        <div class="thesis-meta">
          ${escapeHtml(item.publication_date || "n/a")} · ${escapeHtml(item.language || "n/a")} ·
          ${escapeHtml(item.degree_program || "Programme not listed")}
        </div>
        <p class="thesis-snippet">${escapeHtml(snippet || "No abstract available.")}</p>
        <div class="badge-row">
          <span class="badge">Similarity: ${(item.similarity * 100).toFixed(1)}%</span>
          ${item.fts_matched ? '<span class="badge badge-fts">Keyword match</span>' : ""}
          <a class="btn-link" href="${escapeHtml(item.source_url)}" target="_blank" rel="noopener noreferrer">Theseus &rarr;</a>
        </div>
      `;
      card.querySelector(".thesis-title").addEventListener("click", () => openThesisModal(item.thesis_id));
      resultsList.appendChild(card);
    }
  }

  async function openThesisModal(thesisId) {
    const resp = await fetch(`/api/thesis/${thesisId}`);
    if (!resp.ok) return;
    const item = await resp.json();

    document.getElementById("modal-title").textContent = item.title || "";
    document.getElementById("modal-meta").textContent =
      `${item.author || "Unknown author"} · ${item.publication_date || "n/a"} · ${item.degree_program || "n/a"} · ${item.language || ""}`;
    document.getElementById("modal-abstract").textContent = item.abstract || "No abstract available in metadata.";

    const tagsEl = document.getElementById("modal-tags");
    tagsEl.innerHTML = "";
    for (const kw of item.keywords || []) {
      const span = document.createElement("span");
      span.className = "badge";
      span.textContent = kw;
      tagsEl.appendChild(span);
    }

    const link = document.getElementById("modal-link");
    link.href = item.source_url || "#";
    modal.classList.remove("hidden");
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  form.addEventListener("submit", runSearch);
  for (const el of [yearFromEl, yearToEl, langEl, clusterEl]) {
    el.addEventListener("change", () => {
      loadMap();
      if (queryInput.value.trim()) runSearch();
    });
  }
  resetBtn.addEventListener("click", () => {
    yearFromEl.value = "";
    yearToEl.value = "";
    langEl.value = "all";
    clusterEl.value = "all";
    loadMap();
    if (queryInput.value.trim()) runSearch();
  });
  window.addEventListener("thesis:select", (e) => openThesisModal(e.detail.thesisId));
  modalClose.addEventListener("click", () => modal.classList.add("hidden"));
  modal.addEventListener("click", (e) => {
    if (e.target === modal) modal.classList.add("hidden");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.classList.contains("hidden")) {
      modal.classList.add("hidden");
    }
  });

  loadMap();
})();
