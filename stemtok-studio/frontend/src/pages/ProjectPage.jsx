import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api/client.js";
import Waveform from "../components/Waveform.jsx";
import AnalysisPanel from "../components/AnalysisPanel.jsx";
import RenderControls from "../components/RenderControls.jsx";

const BUSY_STATES = ["extracting_audio", "splitting_stems", "analyzing", "rendering"];

export default function ProjectPage() {
  const { id } = useParams();
  const [project, setProject] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [plan, setPlan] = useState(null);
  const [planning, setPlanning] = useState(false);
  const pollRef = useRef(null);

  async function refresh() {
    try {
      const [p, s] = await Promise.all([api.getProject(id), api.getStatus(id)]);
      setProject(p);
      setStatus(s);
      if (s.error) setError(s.error);
      return s;
    } catch (err) {
      setError(err.message);
      return null;
    }
  }

  useEffect(() => {
    refresh();
    pollRef.current = setInterval(async () => {
      const s = await refresh();
      if (s && !BUSY_STATES.includes(s.status)) {
        clearInterval(pollRef.current);
      }
    }, 1500);
    return () => clearInterval(pollRef.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  function startPolling() {
    clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      const s = await refresh();
      if (s && !BUSY_STATES.includes(s.status)) clearInterval(pollRef.current);
    }, 1500);
  }

  async function onAnalyze() {
    setError("");
    try {
      await api.analyze(id);
      startPolling();
    } catch (err) {
      setError(err.message);
    }
  }

  async function onRender(opts) {
    setError("");
    try {
      await api.render(id, opts);
      startPolling();
    } catch (err) {
      setError(err.message);
    }
  }

  async function onAutoPlan() {
    setError("");
    setPlanning(true);
    try {
      const p = await api.autoplan(id, { clip_length: 30, use_ai: true });
      setPlan(p);
    } catch (err) {
      setError(err.message);
    } finally {
      setPlanning(false);
    }
  }

  if (!project) return <div className="page">Loading…</div>;

  const busy = status && BUSY_STATES.includes(status.status);
  const analysis = project.analysis;

  return (
    <div className="page">
      <h1>{project.name}</h1>
      <p className="muted">Source: {project.source_filename}</p>

      {status && (
        <div className="statusbar">
          <div className="statuslabel">
            <strong>{prettyStatus(status.status)}</strong>
            {status.message ? ` — ${status.message}` : ""}
          </div>
          <div className="progress">
            <div className="bar" style={{ width: `${status.progress}%` }} />
          </div>
        </div>
      )}

      {error && <div className="error">{error}</div>}

      {!analysis && !busy && (
        <div className="card">
          <p>Step 1 — extract audio, split stems and analyze the track.</p>
          <button className="primary" onClick={onAnalyze}>Run analysis</button>
        </div>
      )}

      {analysis && (
        <>
          <div className="card">
            <h2>Waveform</h2>
            <Waveform
              peaks={analysis.waveform_peaks}
              sections={analysis.sections}
              duration={analysis.duration}
            />
          </div>
          <AnalysisPanel analysis={analysis} />

          <div className="card ai-director">
            <div className="ai-head">
              <h2>AI director</h2>
              <button className="primary" onClick={onAutoPlan} disabled={planning || busy}>
                {planning ? "Thinking…" : "✨ Auto-edit with AI"}
              </button>
            </div>
            <p className="muted small">
              Builds a full edit (style, hook timing, stems, captions) from the
              analysis. Uses a local Gemma model if running, else a deterministic
              planner — always free and offline.
            </p>
            {plan && (
              <div className="plan">
                <div className="plan-engine">
                  Plan by <strong>{plan.engine === "ai" ? "local Gemma AI" : "heuristic director"}</strong>
                </div>
                {plan.explanation && <p className="plan-expl">{plan.explanation}</p>}
                <ul className="plan-notes">
                  {plan.notes.map((n, i) => <li key={i}>{n}</li>)}
                </ul>
                <p className="muted small">
                  Applied below — review and tweak, then render.
                </p>
              </div>
            )}
          </div>

          <RenderControls
            analysis={analysis}
            onRender={onRender}
            disabled={busy}
            plan={plan}
          />
        </>
      )}

      {project.exports && project.exports.length > 0 && (
        <div className="card">
          <h2>Exports</h2>
          <div className="exports">
            {project.exports.map((name) => (
              <div className="export" key={name}>
                <video
                  src={api.exportUrl(name)}
                  controls
                  className="preview"
                />
                <a className="download" href={api.exportUrl(name)} download>
                  ⬇ {name}
                </a>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function prettyStatus(s) {
  return (
    {
      created: "Ready",
      extracting_audio: "Extracting audio",
      splitting_stems: "Splitting stems",
      analyzing: "Analyzing",
      analyzed: "Analyzed",
      rendering: "Rendering",
      rendered: "Rendered",
      error: "Error",
    }[s] || s
  );
}
