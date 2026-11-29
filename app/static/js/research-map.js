window.ThesisMap = (() => {
  let cachedPoints = [];

  function render(points, queryPoint = null) {
    cachedPoints = points || [];
    const mapEl = document.getElementById("research-map");
    const metaEl = document.getElementById("map-meta");

    if (!cachedPoints.length) {
      Plotly.purge(mapEl);
      mapEl.innerHTML = '<div class="empty-state">No clustered theses match the current filters.</div>';
      metaEl.textContent = "0 points";
      return;
    }

    const byCluster = new Map();
    for (const p of cachedPoints) {
      if (!byCluster.has(p.cluster_id)) {
        byCluster.set(p.cluster_id, { label: p.cluster_label || `Cluster ${p.cluster_id}`, pts: [] });
      }
      byCluster.get(p.cluster_id).pts.push(p);
    }

    const traces = [];
    for (const [cid, group] of byCluster.entries()) {
      traces.push({
        type: "scattergl",
        mode: "markers",
        name: `${group.label} (${group.pts.length})`,
        x: group.pts.map((p) => p.x),
        y: group.pts.map((p) => p.y),
        customdata: group.pts.map((p) => p.thesis_id),
        text: group.pts.map(
          (p) =>
            `<b>${escapeHtml(p.title)}</b><br>Year: ${p.publication_date || "n/a"} | Lang: ${p.language}<br>Programme: ${escapeHtml(p.degree_program || "n/a")}`
        ),
        hovertemplate: "%{text}<extra></extra>",
        marker: { size: 7, opacity: 0.8 },
      });
    }

    if (queryPoint) {
      traces.push({
        type: "scatter",
        mode: "markers+text",
        name: "Your Query",
        x: [queryPoint.x],
        y: [queryPoint.y],
        text: ["Query"],
        textposition: "top center",
        marker: { size: 15, color: "#0f172a", symbol: "star", line: { color: "#ff5000", width: 2 } },
        hovertemplate: `<b>Query:</b> ${escapeHtml(queryPoint.label)}<extra></extra>`,
      });
    }

    Plotly.newPlot(
      mapEl,
      traces,
      {
        margin: { t: 10, r: 10, b: 30, l: 30 },
        hovermode: "closest",
        legend: { orientation: "h", y: -0.18, font: { size: 11 } },
        xaxis: { showgrid: true, zeroline: false, title: "UMAP-1" },
        yaxis: { showgrid: true, zeroline: false, title: "UMAP-2" },
      },
      { responsive: true, displayModeBar: true }
    );

    mapEl.on("plotly_click", (evt) => {
      const pt = evt.points && evt.points[0];
      if (pt && pt.customdata) {
        window.dispatchEvent(new CustomEvent("thesis:select", { detail: { thesisId: pt.customdata } }));
      }
    });

    metaEl.textContent = `${cachedPoints.length} theses plotted`;
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  return { render };
})();
