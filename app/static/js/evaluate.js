(() => {
  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  async function init() {
    const resp = await fetch("/api/evaluation");
    const data = await resp.json();
    if (!data.has_results) return;

    renderChart(data.summary);
    renderTable(data.baseline, data.rag);
  }

  function renderChart(summary) {
    const el = document.getElementById("eval-chart");
    if (!el || !summary) return;

    const b = summary.baseline || {};
    const r = summary.rag || {};
    const categories = ["Refusal Correctness (%)", "Citation Existence (%)", "Answered w/ Valid Citations (%)"];
    const bVals = [
      ((b.refusal_correct_rate || 0) * 100).toFixed(1),
      ((b.mean_citation_existence || 0) * 100).toFixed(1),
      b.count ? (((b.answered_with_valid_citations || 0) / b.count) * 100).toFixed(1) : 0,
    ];
    const rVals = [
      ((r.refusal_correct_rate || 0) * 100).toFixed(1),
      ((r.mean_citation_existence || 0) * 100).toFixed(1),
      r.count ? (((r.answered_with_valid_citations || 0) / r.count) * 100).toFixed(1) : 0,
    ];

    Plotly.newPlot(
      el,
      [
        {
          type: "bar",
          name: "Plain LLM (Baseline A)",
          x: categories,
          y: bVals.map(Number),
          marker: { color: "#94a3b8" },
          text: bVals.map((v) => `${v}%`),
          textposition: "outside",
        },
        {
          type: "bar",
          name: "Theseus-Grounded RAG (Experimental B)",
          x: categories,
          y: rVals.map(Number),
          marker: { color: "#1d4ed8" },
          text: rVals.map((v) => `${v}%`),
          textposition: "outside",
        },
      ],
      {
        barmode: "group",
        paper_bgcolor: "#ffffff",
        plot_bgcolor: "#fcfcfd",
        margin: { t: 24, r: 16, b: 40, l: 42 },
        yaxis: { range: [0, 115], gridcolor: "#f1f5f9", title: "Percentage (%)" },
        legend: { orientation: "h", y: -0.18 },
        font: { family: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif", color: "#334155" },
      },
      { responsive: true, displayModeBar: false }
    );
  }

  function renderTable(baseline, rag) {
    const tbody = document.getElementById("eval-tbody");
    if (!tbody) return;
    const baseById = new Map((baseline || []).map((x) => [x.question_id, x]));

    tbody.innerHTML = (rag || [])
      .map((r) => {
        const b = baseById.get(r.question_id) || {};
        const p5 = r.precision_at_5 !== null && r.precision_at_5 !== undefined ? `${(r.precision_at_5 * 100).toFixed(0)}%` : "—";
        const citeText = r.status === "refused" ? "Refused (0)" : `${r.valid_citations} valid / ${r.invalid_citations} invalid`;
        return `
          <tr>
            <td class="mono"><strong>${esc(r.question_id)}</strong></td>
            <td><span class="badge">${esc(r.category)}</span></td>
            <td>${esc(r.question)}</td>
            <td class="mono">${esc(r.expected_behavior)}</td>
            <td><span class="badge">${esc(b.status || "n/a")}</span> ${b.refusal_correct ? "✓" : "✗"}</td>
            <td><span class="badge ${r.refusal_correct ? "badge-fts" : ""}">${esc(r.status)}</span> ${r.refusal_correct ? "✓" : "✗"}</td>
            <td class="mono">${p5}</td>
            <td class="mono">${citeText}</td>
          </tr>
        `;
      })
      .join("");
  }

  init();
})();
