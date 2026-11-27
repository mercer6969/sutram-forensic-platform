import React, { useState } from "react";
import { api } from "./api.js";
import Timeline from "./components/Timeline.jsx";
import Leads from "./components/Leads.jsx";
import Graph from "./components/Graph.jsx";
import Summary from "./components/Summary.jsx";
import Profile from "./components/Profile.jsx";

const TABS = ["Summary", "Timeline", "Leads", "Graph", "Profile"];

export default function App() {
  const [caseId, setCaseId] = useState(null);
  const [data, setData] = useState(null);
  const [tab, setTab] = useState("Summary");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function loadCaseResults(id) {
    const [timeline, leads, graph, summary, profile] = await Promise.all(
      ["timeline", "leads", "graph", "summary", "profile"].map((w) => api.get(id, w))
    );
    setCaseId(id);
    setData({ timeline, leads, graph, summary, profile });
  }

  async function analyse(e) {
    const files = e.target.files;
    if (!files.length) return;
    setError("");
    try {
      setBusy("Uploading evidence…");
      const { id } = await api.createCase();
      await api.upload(id, files);
      setBusy("Running the five-phase pipeline…");
      await api.run(id);
      await loadCaseResults(id);
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy("");
    }
  }

  async function runSample() {
    setError("");
    try {
      setBusy("Generating synthetic mobile evidence & running pipeline…");
      const { id } = await api.loadSample();
      await loadCaseResults(id);
    } catch (err) {
      setError(String(err.message || err));
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="app">
      <header>
        <h1>Forensic Intelligence Dashboard</h1>
        <label className="btn">
          Upload extracted SQLite databases
          <input type="file" multiple hidden onChange={analyse} />
        </label>
        <button className="btn ghost" type="button" disabled={Boolean(busy)} onClick={runSample}>
          Load Sample Case
        </button>
        {caseId && (
          <a className="btn ghost" href={api.reportUrl(caseId)} target="_blank" rel="noreferrer">
            Open report
          </a>
        )}
        {caseId && (
          <a className="btn ghost" href={api.timesketchUrl(caseId)}>
            Timesketch CSV
          </a>
        )}
      </header>
      {busy && <p className="note">{busy}</p>}
      {error && <p className="error">{error}</p>}
      {!data && !busy && (
        <p className="note">
          Select databases from a mobile extraction (e.g. mmssms.db, calllog.db, History, msgstore.db) or click{" "}
          <strong>Load Sample Case</strong> to run the five-phase pipeline on synthetic Android evidence immediately.
        </p>
      )}
      {data && (
        <>
          <nav>
            {TABS.map((t) => (
              <button key={t} className={t === tab ? "active" : ""} onClick={() => setTab(t)}>
                {t}
              </button>
            ))}
          </nav>
          {tab === "Summary" && <Summary summary={data.summary} />}
          {tab === "Timeline" && <Timeline caseId={caseId} initial={data.timeline} />}
          {tab === "Leads" && <Leads leads={data.leads} />}
          {tab === "Graph" && <Graph graph={data.graph} />}
          {tab === "Profile" && <Profile profile={data.profile} />}
        </>
      )}
    </div>
  );
}
