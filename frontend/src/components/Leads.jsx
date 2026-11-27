import React from "react";

export default function Leads({ leads }) {
  if (!leads.length) return <p className="note">No leads were generated for this case.</p>;
  return (
    <section className="cards">
      {leads.map((l) => (
        <article key={l.id}>
          <div className="score">{l.score}</div>
          <h3>{l.id} · {l.title}</h3>
          <p>{l.rationale}</p>
          <p className="muted">Evidence: {l.evidence_ids.join(", ")}</p>
        </article>
      ))}
    </section>
  );
}
