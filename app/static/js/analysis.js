(() => {
  const form = document.getElementById("analysis-form");
  const queryInput = document.getElementById("analysis-query");
  const topkEl = document.getElementById("param-topk");
  const minThemeEl = document.getElementById("param-mintheme");
  const maxPairEl = document.getElementById("param-maxpair");

  const emptyEl = document.getElementById("analysis-empty");
  const resultsEl = document.getElementById("analysis-results");

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  async function runAnalysis(e) {
    e.preventDefault();
    const query = queryInput.value.trim();
    if (!query) return;

    emptyEl.classList.remove("hidden");
    emptyEl.innerHTML = '<p class="empty-title">Analyzing indexed theses…</p><p class="empty-desc">Extracting themes, co-occurrences, and programme associations.</p>';
    resultsEl.classList.add("hidden");

    const resp = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query,
        top_k: Number(topkEl.value),
        min_theme_count: Number(minThemeEl.value),
        max_pair_count: Number(maxPairEl.value),
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      emptyEl.innerHTML = `<p class="empty-title">Error</p><p class="empty-desc">${esc(data.error || "Analysis failed.")}</p>`;
      return;
    }

    emptyEl.classList.add("hidden");
    resultsEl.classList.remove("hidden");
    renderEvidence(data.evidence_indicators);
    renderThemes(data);
    renderProgrammes(data.programmes);
    renderProposal(data.proposal_template);
  }

  function renderEvidence(ev) {
    const badge = document.getElementById("ev-label");
    badge.textContent = ev.label;
    badge.className = `ev-badge ev-${ev.label.toLowerCase()}`;
    document.getElementById("ev-sim").textContent = `${(ev.mean_similarity * 100).toFixed(1)}%`;
    document.getElementById("ev-records").textContent = `${ev.supporting_records} / ${ev.distinct_records}`;
    document.getElementById("ev-years").textContent =
      ev.year_min && ev.year_max ? `${ev.year_min}–${ev.year_max} (${ev.year_spread}y)` : "n/a";
    document.getElementById("ev-meta").textContent = `${ev.metadata_completeness_pct}%`;
    document.getElementById("ev-rationale").textContent = ev.rationale;
  }

  function renderThemes(data) {
    const interBox = document.getElementById("intersections-box");
    const themesBox = document.getElementById("themes-box");
    const lowBox = document.getElementById("lowrep-box");

    document.getElementById("themes-count").textContent = `${data.themes.length} themes`;

    const intersections = data.intersections || [];
    if (data.evidence_indicators && data.evidence_indicators.label === "Insufficient") {
      interBox.innerHTML = '<div class="low-sim-banner">Insufficient evidence: gap intersections and theme counts are withheld to avoid misleading results from unrelated theses.</div>';
    } else {
      interBox.innerHTML = intersections.length
        ? intersections
            .slice(0, 6)
            .map(
              (i) => `
          <div class="mini-card">
            <div><strong>${esc(i.theme_a)}</strong> (${i.theme_a_count}) &times; <strong>${esc(i.theme_b)}</strong> (${i.theme_b_count})</div>
            <div class="meta-label">Co-occurrences: ${i.co_occurrence_count} · Underexplored intersection</div>
          </div>`
            )
            .join("")
        : '<p class="empty-desc">No underexplored intersections found at current thresholds.</p>';
    }

    themesBox.innerHTML = (data.themes || []).slice(0, 12).map((t) => `<span class="badge">${esc(t.theme)} (${t.count})</span>`).join("") || '<span class="empty-desc">None</span>';
    const lowRep = (data.representation && data.representation.low_representation) || [];
    lowBox.innerHTML = lowRep.slice(0, 10).map((t) => `<span class="badge">${esc(t.theme)} (${t.count})</span>`).join("") || '<span class="empty-desc">None</span>';
  }

  function renderProgrammes(prog) {
    const directBox = document.getElementById("direct-programmes-box");
    const inferredBox = document.getElementById("inferred-programmes-box");

    const direct = (prog && prog.direct_matches) || [];
    directBox.innerHTML = direct.length
      ? direct
        .slice(0, 6)
        .map(
          (d) => `
          <div class="mini-card">
            <div class="badge-row"><strong>${esc(d.programme)}</strong> <span class="badge badge-fts">${d.thesis_count} thesis(es)</span></div>
            <div class="meta-label">${d.supporting_theses.slice(0, 2).map((t) => `<a class="btn-link" href="${esc(t.source_url)}" target="_blank" rel="noopener noreferrer">${esc(t.title.slice(0, 48))}… &nearr;</a>`).join(" · ")}</div>
          </div>`
        )
        .join("")
      : '<p class="empty-desc">No direct degree_program metadata in retrieved records.</p>';

    const inferred = (prog && prog.inferred_matches) || [];
    inferredBox.innerHTML = inferred.length
      ? inferred
        .map(
          (m) => `
          <div class="mini-card">
            <div class="badge-row"><strong>${esc(m.programme)}</strong> <span class="badge">related (inferred) · ${(m.similarity * 100).toFixed(1)}%</span></div>
            <div class="meta-label">${esc(m.school)} · <a class="btn-link" href="${esc(m.source_url)}" target="_blank" rel="noopener noreferrer">Official page &nearr;</a></div>
          </div>`
        )
        .join("")
      : '<p class="empty-desc">No inferred programme matches.</p>';
  }

  function renderProposal(prop) {
    const box = document.getElementById("proposal-box");
    const refsHtml = (prop.supporting_thesis_references || [])
      .map(
        (r) =>
          `<li><a class="btn-link" href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a> (${esc(r.publication_date || "n/a")}, <code>${esc(r.oai_id)}</code>)</li>`
      )
      .join("");

    box.innerHTML = `
      <div class="mini-card"><strong>1. Research Title</strong><p>${esc(prop.research_title)}</p></div>
      <div class="mini-card"><strong>2. Background</strong><p>${esc(prop.background)}</p></div>
      <div class="mini-card"><strong>3. Observed Landscape</strong><p>${esc(prop.observed_research_landscape)}</p></div>
      <div class="mini-card"><strong>4. Potential Opportunity</strong><p>${esc(prop.potential_research_opportunity)}</p></div>
      <div class="mini-card"><strong>5. Research Question</strong><p>${esc(prop.research_question)}</p></div>
      <div class="mini-card"><strong>6. Objectives</strong><ul>${(prop.objectives || []).map((o) => `<li>${esc(o)}</li>`).join("")}</ul></div>
      <div class="mini-card"><strong>7. Suggested Methodology</strong><p>${esc(prop.suggested_methodology)}</p></div>
      <div class="mini-card"><strong>8. Supporting References</strong><ul>${refsHtml || "<li>None</li>"}</ul></div>
      <div class="mini-card"><strong>9. Limitations</strong><ul>${(prop.limitations || []).map((l) => `<li>${esc(l)}</li>`).join("")}</ul></div>
    `;
  }

  form.addEventListener("submit", runAnalysis);
})();

