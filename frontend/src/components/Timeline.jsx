import React, { useState } from "react";
import { api } from "../api.js";

export default function Timeline({ caseId, initial }) {
  const [res, setRes] = useState(initial);
  const [minP, setMinP] = useState(0);
  const [deleted, setDeleted] = useState(false);

  async function refresh(p, d) {
    setRes(await api.get(caseId, "timeline", `?min_priority=${p}&deleted_only=${d}`));
  }
  return (
    <section>
      <div className="filters">
        <label>
          Min priority: <b>{minP}</b>
          <input type="range" min="0" max="100" value={minP}
            onChange={(e) => { const v = +e.target.value; setMinP(v); refresh(v, deleted); }} />
        </label>
        <label>
          <input type="checkbox" checked={deleted}
            onChange={(e) => { setDeleted(e.target.checked); refresh(minP, e.target.checked); }} />
          Recovered (deleted) only
        </label>
        <span className="muted">{res.count} events · {res.sessions.length} sessions</span>
      </div>
      <div className="scroll">
        <table>
          <thead><tr><th>Time (UTC)</th><th>Source</th><th>Event</th><th>Priority</th></tr></thead>
          <tbody>
            {res.events.map((e) => (
              <tr key={e.id} className={e.deleted ? "deleted" : e.noise ? "noise" : ""}>
                <td>{e.ts.slice(0, 19).replace("T", " ")}</td>
                <td>{e.source}</td>
                <td>
                  {e.summary}
                  {e.deleted && <span className="tag">deleted</span>}
                  {e.text && <div className="muted">{e.text.slice(0, 140)}</div>}
                </td>
                <td><div className="bar"><div style={{ width: `${e.priority}%` }} /></div> {e.priority}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
