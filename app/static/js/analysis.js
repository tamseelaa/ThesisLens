(() => {
  const form = document.getElementById("analysis-form");
  const queryInput = document.getElementById("analysis-query");
  const topkEl = document.getElementById("param-topk");
  const minThemeEl = document.getElementById("param-mintheme");
  const maxPairEl = document.getElementById("param-maxpair");

  const emptyEl = document.getElementById("analysis-empty");
  const resultsEl = document.getElementById("analysis-results");

  const providerSelect = document.getElementById("ai-provider");
  const modelSelect = document.getElementById("ai-model");
  const modelWrap = document.getElementById("ollama-model-wrap");
  const consentWrap = document.getElementById("api-consent-wrap");
  const consentCheckbox = document.getElementById("api-consent-checkbox");
  const synthesizeBtn = document.getElementById("synthesize-btn");
  const aiStatusMsg = document.getElementById("ai-status-msg");

  let lastQuery = "";

  async function loadProviders() {
    try {
      const resp = await fetch("/api/providers");
      const data = await resp.json();
      modelSelect.innerHTML = "";
      const models = (data.ollama && data.ollama.models) || [];
      if (data.ollama && data.ollama.reachable && models.length) {
        const preferred =
          models.find((m) => m.includes("qwen2.5:1.5b")) ||
          models.find((m) => m.includes("qwen2.5") || m.includes("llama3.2")) ||
          models[0];
        for (const m of models) {
          const opt = document.createElement("option");
          opt.value = m;
          opt.textContent = m;
          if (m === preferred) opt.selected = true;
          modelSelect.appendChild(opt);
        }
      } else {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = data.ollama && data.ollama.reachable ? "No local models installed" : "Ollama unavailable";
        modelSelect.appendChild(opt);
      }
      if (!data.api || !data.api.enabled) {
        const apiOpt = providerSelect.querySelector('option[value="api"]');
        if (apiOpt) apiOpt.textContent = "External API (Not configured)";
      }
    } catch (_) {
      modelSelect.innerHTML = '<option value="">Could not check Ollama</option>';
    }
  }

  providerSelect.addEventListener("change", () => {
    const isApi = providerSelect.value === "api";
    consentWrap.classList.toggle("hidden", !isApi);
    modelWrap.classList.toggle("hidden", isApi);
  });

  function showAiStatus(text, kind = "info") {
    aiStatusMsg.textContent = text;
    aiStatusMsg.className = `ai-status-msg ai-status-${kind}`;
    aiStatusMsg.classList.remove("hidden");
  }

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
    lastQuery = query;
    aiStatusMsg.classList.add("hidden");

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
          <div class="mini-card intersection-card">
            <div class="intersection-pair">
              <strong>${esc(i.theme_a)}</strong> <span class="count-inline">(${i.theme_a_count})</span>
              <span class="pair-x">&times;</span>
              <strong>${esc(i.theme_b)}</strong> <span class="count-inline">(${i.theme_b_count})</span>
            </div>
            <span class="badge badge-gap">${i.co_occurrence_count} ${i.co_occurrence_count === 1 ? "co-occurrence" : "co-occurrences"}</span>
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
            <div class="prog-header">
              <strong>${esc(d.programme)}</strong>
              <span class="badge badge-fts">${d.thesis_count} ${d.thesis_count === 1 ? "thesis" : "theses"}</span>
            </div>
            <div class="prog-links">${d.supporting_theses.slice(0, 2).map((t) => `<a class="btn-link" href="${esc(t.source_url)}" target="_blank" rel="noopener noreferrer">${esc(t.title.slice(0, 52))}… &nearr;</a>`).join("")}</div>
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
            <div class="prog-header">
              <strong>${esc(m.programme)}</strong>
              <span class="badge badge-inferred">Inferred &middot; ${(m.similarity * 100).toFixed(1)}%</span>
            </div>
            <div class="meta-label">${esc(m.school)} &middot; <a class="btn-link" href="${esc(m.source_url)}" target="_blank" rel="noopener noreferrer">Official page &nearr;</a></div>
          </div>`
        )
        .join("")
      : '<p class="empty-desc">No inferred programme matches.</p>';
  }

  function renderProposal(prop) {
    const box = document.getElementById("proposal-box");
    const evPill = document.getElementById("proposal-ev-pill");
    if (evPill) evPill.textContent = `Evidence: ${prop.evidence_level || "n/a"}`;

    const refsHtml = (prop.supporting_thesis_references || [])
      .map(
        (r, idx) =>
          `<li><span class="ref-num">[${idx + 1}]</span> <a class="btn-link" href="${esc(r.source_url)}" target="_blank" rel="noopener noreferrer">${esc(r.title)}</a> <span class="meta-label">(${esc(r.publication_date || "n/a")}, <code>${esc(r.oai_id)}</code>)</span></li>`
      )
      .join("");

    box.innerHTML = `
      <div class="prop-hero">
        <div class="prop-section-label">1. Research Title</div>
        <h3 class="prop-title">${esc(prop.research_title)}</h3>
        <div class="prop-section-label" style="margin-top:12px;">2. Background</div>
        <p class="prop-lede">${esc(prop.background)}</p>
      </div>

      <div class="prop-two-col">
        <div class="prop-block">
          <div class="prop-section-label">3. Observed Research Landscape</div>
          <p>${esc(prop.observed_research_landscape)}</p>
        </div>
        <div class="prop-block prop-block-accent">
          <div class="prop-section-label">4. Potential Research Opportunity</div>
          <p>${esc(prop.potential_research_opportunity)}</p>
        </div>
      </div>

      <div class="prop-rq-callout">
        <div class="prop-section-label">5. Proposed Research Question</div>
        <p class="prop-rq-text">${esc(prop.research_question)}</p>
      </div>

      <div class="prop-two-col">
        <div class="prop-block">
          <div class="prop-section-label">6. Objectives</div>
          <ul>${(prop.objectives || []).map((o) => `<li>${esc(o)}</li>`).join("")}</ul>
        </div>
        <div class="prop-block">
          <div class="prop-section-label">7. Suggested Methodology</div>
          <p>${esc(prop.suggested_methodology)}</p>
        </div>
      </div>

      <div class="prop-footer-grid">
        <div class="prop-block">
          <div class="prop-section-label">8. Supporting Thesis References</div>
          <ol class="prop-refs">${refsHtml || "<li>None</li>"}</ol>
        </div>
        <div class="prop-block prop-limitations">
          <div class="prop-section-label">9. Limitations &amp; Scope</div>
          <ul>${(prop.limitations || []).map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
        </div>
      </div>
    `;

    const copyBtn = document.getElementById("copy-proposal-btn");
    if (copyBtn) {
      copyBtn.onclick = async () => {
        const text = [
          `# ${prop.research_title}`,
          `\n## Background\n${prop.background}`,
          `\n## Research Question\n${prop.research_question}`,
          `\n## Observed Landscape\n${prop.observed_research_landscape}`,
          `\n## Potential Opportunity\n${prop.potential_research_opportunity}`,
          `\n## Objectives\n${(prop.objectives || []).map((o) => `- ${o}`).join("\n")}`,
          `\n## Suggested Methodology\n${prop.suggested_methodology}`,
          `\n## Limitations\n${(prop.limitations || []).map((l) => `- ${l}`).join("\n")}`,
        ].join("\n");
        try {
          await navigator.clipboard.writeText(text);
          copyBtn.textContent = "Copied!";
          setTimeout(() => { copyBtn.textContent = "Copy brief"; }, 1800);
        } catch (_) {}
      };
    }
  }

  form.addEventListener("submit", runAnalysis);

  synthesizeBtn.addEventListener("click", async () => {
    if (!lastQuery) return;
    synthesizeBtn.disabled = true;
    synthesizeBtn.textContent = "Synthesizing…";
    showAiStatus("Running grounded synthesis from validated evidence packet…", "info");

    try {
      const resp = await fetch("/api/synthesize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: lastQuery,
          provider: providerSelect.value,
          model: modelSelect.value,
          explicit_api_consent: consentCheckbox.checked,
          top_k: Number(topkEl.value),
          min_theme_count: Number(minThemeEl.value),
          max_pair_count: Number(maxPairEl.value),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showAiStatus(data.error || "Synthesis failed.", "error");
        return;
      }

      renderProposal(data.proposal);
      const rejectedNote =
        data.rejected_citations && data.rejected_citations.length
          ? ` (${data.rejected_citations.length} unverified citation(s) rejected server-side)`
          : "";
      const meta = data.status === "refused"
        ? data.message
        : `${data.message} · Provider: ${data.provider} (${data.model}) · ${data.latency_ms} ms${rejectedNote}`;
      showAiStatus(meta, data.status === "refused" ? "warn" : "ok");
    } catch (_) {
      showAiStatus("Network or server error during synthesis.", "error");
    } finally {
      synthesizeBtn.disabled = false;
      synthesizeBtn.textContent = "Generate Grounded Proposal (AI)";
    }
  });

  loadProviders();
})();

