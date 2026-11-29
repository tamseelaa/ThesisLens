window.ThesisMap = (() => {
  let cachedPoints = [];

  // Editorial colorblind-safe palette (muted cobalt, teal, ochre, crimson, plum, cerulean, olive, slate)
  const PALETTE = [
    "#1d4ed8",
    "#0f766e",
    "#b45309",
    "#be123c",
    "#6d28d9",
    "#0369a1",
    "#4d7c0f",
    "#475569",
  ];

  function shortLabel(rawLabel, clusterId) {
    if (!rawLabel) return `Topic ${clusterId + 1}`;
    const parts = rawLabel.split("·").map((s) =>
      s
        .trim()
        .replace(/Tutkinto-Ohjelma/gi, "")
        .replace(/Degree Programme In/gi, "")
        .replace(/\s+/g, " ")
        .trim()
    ).filter(Boolean);
    const top = parts.slice(0, 2).join(" · ");
    return top.length > 36 ? `${top.slice(0, 34)}…` : top || `Topic ${clusterId + 1}`;
  }

  function median(values) {
    if (!values.length) return 0;
    const sorted = [...values].sort((a, b) => a - b);
    const mid = Math.floor(sorted.length / 2);
    return sorted.length % 2 !== 0 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
  }

  function render(points, queryPoint = null, matchedIds = []) {
    cachedPoints = points || [];
    const mapEl = document.getElementById("research-map");
    const metaEl = document.getElementById("map-meta");
    const matchSet = new Set(matchedIds || []);
    const hasSearch = matchSet.size > 0;

    if (!cachedPoints.length) {
      Plotly.purge(mapEl);
      mapEl.innerHTML = '<div class="empty-state">No clustered theses match the current filters.</div>';
      metaEl.textContent = "0 theses";
      return;
    }

    const byCluster = new Map();
    for (const p of cachedPoints) {
      if (!byCluster.has(p.cluster_id)) {
        byCluster.set(p.cluster_id, {
          label: shortLabel(p.cluster_label, p.cluster_id),
          pts: [],
        });
      }
      byCluster.get(p.cluster_id).pts.push(p);
    }

    const traces = [];
    const annotations = [];

    for (const [cid, group] of byCluster.entries()) {
      const color = PALETTE[cid % PALETTE.length];
      const basePts = hasSearch ? group.pts.filter((p) => !matchSet.has(p.thesis_id)) : group.pts;

      if (basePts.length) {
        traces.push({
          type: "scatter",
          mode: "markers",
          name: `${group.label} (${group.pts.length})`,
          x: basePts.map((p) => p.x),
          y: basePts.map((p) => p.y),
          customdata: basePts.map((p) => p.thesis_id),
          text: basePts.map(
            (p) =>
              `<b>${escapeHtml(p.title)}</b><br>` +
              `<span style="color:#64748b">${p.publication_date || "n/a"} · ${p.language || "n/a"} · ${escapeHtml(p.degree_program || "Programme n/a")}</span>`
          ),
          hovertemplate: "%{text}<extra></extra>",
          marker: {
            size: hasSearch ? 5.5 : 6.5,
            color,
            opacity: hasSearch ? 0.22 : 0.72,
            line: { color: "#ffffff", width: 0.4 },
          },
        });
      }

      if (group.pts.length >= 12) {
        annotations.push({
          x: median(group.pts.map((p) => p.x)),
          y: median(group.pts.map((p) => p.y)),
          text: `<b>${escapeHtml(group.label.split("·")[0].trim())}</b>`,
          showarrow: false,
          font: { size: 10.5, color: "#0f172a", family: "Inter, -apple-system, sans-serif" },
          bgcolor: "rgba(255, 255, 255, 0.82)",
          bordercolor: "rgba(148, 163, 184, 0.45)",
          borderwidth: 1,
          borderpad: 3,
        });
      }
    }

    if (hasSearch) {
      const matchedPts = cachedPoints.filter((p) => matchSet.has(p.thesis_id));
      if (matchedPts.length) {
        traces.push({
          type: "scatter",
          mode: "markers",
          name: `Top Matches (${matchedPts.length})`,
          x: matchedPts.map((p) => p.x),
          y: matchedPts.map((p) => p.y),
          customdata: matchedPts.map((p) => p.thesis_id),
          text: matchedPts.map(
            (p) =>
              `<b>${escapeHtml(p.title)}</b><br>` +
              `<span style="color:#64748b">${p.publication_date || "n/a"} · ${p.language || "n/a"} · ${escapeHtml(p.degree_program || "Programme n/a")}</span>`
          ),
          hovertemplate: "%{text}<extra></extra>",
          marker: {
            size: 10,
            color: "#ff5000",
            opacity: 0.95,
            line: { color: "#0f172a", width: 1.5 },
          },
        });
      }
    }

    if (queryPoint) {
      traces.push({
        type: "scatter",
        mode: "markers",
        name: "Your Query",
        x: [queryPoint.x],
        y: [queryPoint.y],
        marker: {
          size: 14,
          color: "#0f172a",
          symbol: "diamond",
          line: { color: "#ff5000", width: 2.5 },
        },
        hovertemplate: `<b>Query:</b> ${escapeHtml(queryPoint.label)}<extra></extra>`,
      });
      annotations.push({
        x: queryPoint.x,
        y: queryPoint.y,
        text: "<b>Your Query</b>",
        showarrow: true,
        arrowhead: 2,
        arrowsize: 0.8,
        arrowcolor: "#0f172a",
        ax: 0,
        ay: -26,
        font: { size: 11, color: "#ffffff" },
        bgcolor: "#0f172a",
        borderpad: 4,
      });
    }

    Plotly.newPlot(
      mapEl,
      traces,
      {
        paper_bgcolor: "#ffffff",
        plot_bgcolor: "#fcfcfd",
        font: { family: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif", color: "#334155" },
        margin: { t: 14, r: 14, b: 14, l: 14 },
        hovermode: "closest",
        hoverlabel: { bgcolor: "#ffffff", bordercolor: "#cbd5e1", font: { size: 12, color: "#0f172a" } },
        legend: {
          orientation: "h",
          y: -0.06,
          x: 0,
          font: { size: 11, color: "#334155" },
          itemsizing: "constant",
        },
        xaxis: {
          showgrid: true,
          gridcolor: "#f1f5f9",
          zeroline: false,
          showline: false,
          showticklabels: false,
        },
        yaxis: {
          showgrid: true,
          gridcolor: "#f1f5f9",
          zeroline: false,
          showline: false,
          showticklabels: false,
        },
        annotations,
      },
      { responsive: true, displayModeBar: "hover", modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d"] }
    );

    mapEl.on("plotly_click", (evt) => {
      const pt = evt.points && evt.points[0];
      if (pt && pt.customdata) {
        window.dispatchEvent(new CustomEvent("thesis:select", { detail: { thesisId: pt.customdata } }));
      }
    });

    metaEl.textContent = `${cachedPoints.length.toLocaleString()} theses · ${byCluster.size} clusters`;
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  return { render };
})();
