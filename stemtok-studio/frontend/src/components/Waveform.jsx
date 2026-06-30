// Renders the analysis waveform peaks as an SVG, with section bands tinted
// underneath so intro/verse/chorus/drop are visible at a glance.

const SECTION_COLORS = {
  intro: "#2a3b6b",
  verse: "#2f6b4f",
  chorus: "#b3791f",
  drop: "#b3306b",
  breakdown: "#444",
  outro: "#3a3a5a",
  full: "#333",
};

export default function Waveform({ peaks = [], sections = [], duration = 0 }) {
  const W = 1000;
  const H = 180;
  const mid = H / 2;
  const n = peaks.length || 1;
  const step = W / n;

  const bars = peaks.map((p, i) => {
    const h = Math.max(2, p * (H - 10));
    return (
      <rect
        key={i}
        x={i * step}
        y={mid - h / 2}
        width={Math.max(1, step - 1)}
        height={h}
        rx={1}
        fill="url(#wgrad)"
      />
    );
  });

  const bands =
    duration > 0
      ? sections.map((s, i) => {
          const x = (s.start / duration) * W;
          const w = ((s.end - s.start) / duration) * W;
          return (
            <g key={i}>
              <rect
                x={x}
                y={0}
                width={w}
                height={H}
                fill={SECTION_COLORS[s.label] || "#333"}
                opacity={0.18}
              />
              <text x={x + 4} y={14} fontSize="11" fill="#aab">
                {s.label}
              </text>
            </g>
          );
        })
      : null;

  return (
    <svg className="waveform" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none">
      <defs>
        <linearGradient id="wgrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#00f0ff" />
          <stop offset="100%" stopColor="#ff2bd6" />
        </linearGradient>
      </defs>
      {bands}
      {bars}
    </svg>
  );
}
