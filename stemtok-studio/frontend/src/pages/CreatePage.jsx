import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client.js";

export default function CreatePage() {
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [health, setHealth] = useState(null);
  const navigate = useNavigate();

  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);

  async function onSubmit(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const project = await api.createProject(file);
      navigate(`/project/${project.id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <h1>Create a stem video</h1>
      <p className="muted">
        Upload a local audio or video file. StemTok extracts the audio,
        separates stems, analyzes the track and renders a vertical 1080×1920
        clip with captions and visuals — all on your machine.
      </p>

      {health && (
        <div className={`health ${health.status}`}>
          <span>FFmpeg: {health.ffmpeg ? "✅" : "❌ required"}</span>
          <span>Demucs: {health.demucs ? "✅" : "⚠ fallback band-split"}</span>
        </div>
      )}
      {health &&
        health.notes.map((n, i) => (
          <div key={i} className="note">{n}</div>
        ))}

      <form className="card upload" onSubmit={onSubmit}>
        <label className="dropzone">
          <input
            type="file"
            accept="audio/*,video/*"
            onChange={(e) => setFile(e.target.files[0])}
          />
          {file ? (
            <span>{file.name}</span>
          ) : (
            <span className="muted">Click to choose an MP3, WAV, MP4…</span>
          )}
        </label>
        {error && <div className="error">{error}</div>}
        <button className="primary" disabled={!file || busy}>
          {busy ? "Uploading…" : "Upload & continue"}
        </button>
      </form>
    </div>
  );
}
