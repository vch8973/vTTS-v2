import { useEffect, useState } from "react";
import { api } from "../api/client.js";

export default function TikTokSettingsPage() {
  const [info, setInfo] = useState(null);
  const [ai, setAi] = useState(null);

  useEffect(() => {
    api.tiktokSettings().then(setInfo).catch(() => {});
    api.aiSettings().then(setAi).catch(() => {});
  }, []);

  return (
    <div className="page">
      <h1>TikTok Upload</h1>
      {info && (
        <div className="card">
          <div className="stub-badge">Not implemented yet</div>
          <p>{info.summary}</p>
          <h3>What the future integration will do</h3>
          <ol>
            {info.planned_steps.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ol>
          <p className="muted">{info.for_now}</p>
          <ul className="muted small">
            <li>No username/password is ever requested.</li>
            <li>No browser automation or login.</li>
            <li>No scraping of TikTok.</li>
          </ul>
        </div>
      )}

      {ai && (
        <div className="card">
          <h2>Local AI captions</h2>
          <p>
            Status:{" "}
            <strong>{ai.enabled ? "enabled" : "disabled (using templates)"}</strong>
          </p>
          <p className="muted">{ai.note}</p>
          <p className="muted small">
            Model: <code>{ai.model}</code> · Ollama: <code>{ai.ollama_url}</code>
          </p>
        </div>
      )}
    </div>
  );
}
