import { useState } from "react";

const ALL_STEMS = ["vocals", "drums", "bass", "other"];
const STYLES = [
  { id: "dark_neon", label: "Dark Neon" },
  { id: "clean_minimal", label: "Clean Minimal" },
  { id: "analyzer_grid", label: "Analyzer Grid" },
];

export default function RenderControls({ analysis, onRender, disabled }) {
  const [clipLength, setClipLength] = useState(30);
  const [style, setStyle] = useState("dark_neon");
  const [stems, setStems] = useState([...ALL_STEMS]);
  const [audioMode, setAudioMode] = useState("original");
  const [title, setTitle] = useState("");
  const [startTime, setStartTime] = useState(0);
  const [includeCaptions, setIncludeCaptions] = useState(true);
  const [showProgress, setShowProgress] = useState(true);
  const [showBeat, setShowBeat] = useState(true);
  const [showSpectrum, setShowSpectrum] = useState(false);

  const maxStart = Math.max(0, Math.floor((analysis.duration || 0) - 1));

  function toggleStem(s) {
    setStems((prev) =>
      prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]
    );
  }

  function submit() {
    onRender({
      clip_length: clipLength,
      start_time: startTime,
      style,
      stems: stems.length ? stems : ALL_STEMS,
      audio_mode: audioMode,
      title,
      include_captions: includeCaptions,
      show_progress_bar: showProgress,
      show_beat_marker: showBeat,
      show_spectrum: showSpectrum,
    });
  }

  return (
    <div className="card">
      <h2>Render</h2>

      <div className="field">
        <label>Title text</label>
        <input
          type="text"
          value={title}
          placeholder="(defaults to project name)"
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>

      <div className="field">
        <label>Clip length</label>
        <div className="seg">
          {[15, 30, 60].map((v) => (
            <button
              key={v}
              className={clipLength === v ? "active" : ""}
              onClick={() => setClipLength(v)}
              type="button"
            >
              {v}s
            </button>
          ))}
        </div>
      </div>

      <div className="field">
        <label>Start at: {startTime}s</label>
        <input
          type="range"
          min={0}
          max={maxStart}
          value={startTime}
          onChange={(e) => setStartTime(Number(e.target.value))}
        />
      </div>

      <div className="field">
        <label>Visual style</label>
        <div className="seg">
          {STYLES.map((s) => (
            <button
              key={s.id}
              className={style === s.id ? "active" : ""}
              onClick={() => setStyle(s.id)}
              type="button"
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>

      <div className="field">
        <label>Stems to show</label>
        <div className="chips">
          {ALL_STEMS.map((s) => (
            <button
              key={s}
              type="button"
              className={`chip ${stems.includes(s) ? "on" : ""}`}
              onClick={() => toggleStem(s)}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      <div className="field">
        <label>Audio</label>
        <div className="seg">
          <button
            type="button"
            className={audioMode === "original" ? "active" : ""}
            onClick={() => setAudioMode("original")}
          >
            Original mix
          </button>
          <button
            type="button"
            className={audioMode === "cycle_stems" ? "active" : ""}
            onClick={() => setAudioMode("cycle_stems")}
          >
            Cycle through stems
          </button>
        </div>
      </div>

      <div className="toggles">
        <label>
          <input type="checkbox" checked={includeCaptions}
            onChange={(e) => setIncludeCaptions(e.target.checked)} />
          Captions
        </label>
        <label>
          <input type="checkbox" checked={showProgress}
            onChange={(e) => setShowProgress(e.target.checked)} />
          Progress bar
        </label>
        <label>
          <input type="checkbox" checked={showBeat}
            onChange={(e) => setShowBeat(e.target.checked)} />
          Beat marker
        </label>
        <label>
          <input type="checkbox" checked={showSpectrum}
            onChange={(e) => setShowSpectrum(e.target.checked)} />
          Spectrum bars (vs 3D reflection)
        </label>
      </div>

      <button className="primary big" onClick={submit} disabled={disabled}>
        {disabled ? "Working…" : "Render MP4"}
      </button>
    </div>
  );
}
