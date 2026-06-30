// Shows the rich analysis numbers: BPM, key, loudness, descriptors, bands.

function Stat({ label, value, sub }) {
  return (
    <div className="stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {sub != null && <div className="stat-sub">{sub}</div>}
    </div>
  );
}

function Bar({ label, value }) {
  return (
    <div className="meter">
      <span className="meter-label">{label}</span>
      <div className="meter-track">
        <div className="meter-fill" style={{ width: `${Math.round(value * 100)}%` }} />
      </div>
      <span className="meter-num">{Math.round(value * 100)}</span>
    </div>
  );
}

export default function AnalysisPanel({ analysis }) {
  const d = analysis.descriptors || {};
  const bands = analysis.band_energy || {};
  const sp = analysis.spectral || {};
  return (
    <div className="card">
      <h2>
        Analysis{" "}
        <span className="badge">{analysis.engine}</span>
        {analysis.used_demucs === false && (
          <span className="badge warn">band-split stems</span>
        )}
      </h2>

      <div className="stats">
        <Stat label="BPM" value={analysis.bpm}
          sub={analysis.bpm_confidence != null ? `conf ${Math.round(analysis.bpm_confidence * 100)}%` : null} />
        <Stat label="Key" value={analysis.key}
          sub={analysis.key_confidence != null ? `conf ${Math.round(analysis.key_confidence * 100)}%` : null} />
        <Stat label="Duration" value={`${analysis.duration}s`} />
        <Stat label="Loudness" value={`${analysis.integrated_loudness} dB`} />
        <Stat label="Dynamics" value={analysis.crest_factor_db != null ? `${analysis.crest_factor_db} dB` : "—"} />
        <Stat label="Beats" value={(analysis.beats || []).length} />
      </div>

      {(d.mood || d.energy != null) && (
        <>
          <h3>Vibe</h3>
          <div className="meters">
            {d.energy != null && <Bar label="Energy" value={d.energy} />}
            {d.danceability != null && <Bar label="Danceability" value={d.danceability} />}
            {d.brightness != null && <Bar label="Brightness" value={d.brightness} />}
            {analysis.harmonic_percussive_ratio != null && (
              <Bar label="Percussiveness" value={analysis.harmonic_percussive_ratio} />
            )}
          </div>
          {d.mood && <p className="muted">Overall mood: <strong>{d.mood}</strong></p>}
        </>
      )}

      {Object.keys(bands).length > 0 && (
        <>
          <h3>Frequency balance</h3>
          <div className="meters">
            {Object.entries(bands).map(([k, v]) => (
              <Bar key={k} label={k.replace("_", " ")} value={v} />
            ))}
          </div>
        </>
      )}

      {Object.keys(sp).length > 0 && (
        <p className="muted small">
          Spectral centroid {sp.centroid_hz} Hz · rolloff {sp.rolloff_hz} Hz ·
          ZCR {sp.zero_crossing_rate}
        </p>
      )}
    </div>
  );
}
