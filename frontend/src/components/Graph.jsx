import React from "react";

// Lightweight SVG graph: user in the centre, entities on rings by type. Swap in a force-directed
// library (e.g. d3-force) for large graphs, or open the exported Cypher in Neo4j Browser.
export default function Graph({ graph }) {
  const W = 760, H = 520, cx = W / 2, cy = H / 2;
  const colors = { user: "#16324b", contact: "#1e6f9f", domain: "#38bdf8", place: "#7c9bb5" };
  const others = graph.nodes.filter((n) => n.type !== "user");
  const pos = { device_user: [cx, cy] };
  others.forEach((n, i) => {
    const a = (2 * Math.PI * i) / Math.max(1, others.length);
    const r = n.type === "contact" ? 150 : n.type === "domain" ? 210 : 240;
    pos[n.id] = [cx + r * Math.cos(a), cy + r * Math.sin(a) * 0.85];
  });
  return (
    <section>
      <svg viewBox={`0 0 ${W} ${H}`} className="graph">
        {graph.edges.map((e, i) => (
          <line key={i} x1={pos[e.source]?.[0]} y1={pos[e.source]?.[1]} x2={pos[e.target]?.[0]} y2={pos[e.target]?.[1]}
            stroke={e.kind === "co-occurrence" ? "#f59e0b" : "#c5d4e2"} strokeWidth={Math.min(5, 1 + e.weight / 3)} />
        ))}
        {graph.nodes.map((n) => (
          <g key={n.id} transform={`translate(${pos[n.id]?.[0]},${pos[n.id]?.[1]})`}>
            <circle r={n.type === "user" ? 14 : 6 + Math.min(8, (n.betweenness || 0) * 30)} fill={colors[n.type]}
              stroke={n.deleted ? "#dc2626" : "none"} strokeWidth="3" />
            <text y="-12" textAnchor="middle" fontSize="10">{n.id.split(":").pop().slice(0, 22)}</text>
          </g>
        ))}
      </svg>
      <p className="muted">Red ring = involves deleted activity · amber edge = co-occurrence within 15 min · node size = betweenness. {graph.communities.length} communities.</p>
    </section>
  );
}
