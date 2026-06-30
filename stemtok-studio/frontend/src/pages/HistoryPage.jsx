import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";

export default function HistoryPage() {
  const [projects, setProjects] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.listProjects().then(setProjects).catch((e) => setError(e.message));
  }, []);

  return (
    <div className="page">
      <h1>Project history</h1>
      {error && <div className="error">{error}</div>}
      {projects.length === 0 && <p className="muted">No projects yet.</p>}
      <div className="history">
        {projects.map((p) => (
          <Link className="history-row" to={`/project/${p.id}`} key={p.id}>
            <div className="hr-main">
              <strong>{p.name}</strong>
              <span className="muted small">{p.source_filename}</span>
            </div>
            <div className="hr-meta">
              <span className={`pill ${p.status}`}>{p.status}</span>
              <span className="muted small">{p.export_count} export(s)</span>
              <span className="muted small">
                {new Date(p.created_at).toLocaleString()}
              </span>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
