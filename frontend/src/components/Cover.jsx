// Generisani "omot albuma": isti naziv uvek daje isti gradijent (arhiva nema slike omota).
const PALETTES = [
  ["#1ed760", "#0a4d24"], ["#e8115b", "#4a0720"], ["#ff8a00", "#5c2600"], ["#4f6bff", "#141c5c"],
  ["#b44bff", "#330a4d"], ["#00c2d6", "#00404a"], ["#ff4632", "#4d0f08"], ["#9bd64a", "#284010"],
  ["#ff6437", "#521a08"], ["#7d93a8", "#1d2830"], ["#ffc62e", "#4d3800"], ["#8d67ff", "#21124d"],
];

export function hashString(value) {
  let h = 2166136261;
  for (let i = 0; i < value.length; i += 1) {
    h ^= value.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export function coverStyle(seed) {
  const h = hashString(String(seed || "?"));
  const [a, b] = PALETTES[h % PALETTES.length];
  const angle = h % 360;
  const x = 20 + (h % 60);
  const y = 15 + ((h >> 8) % 60);
  return {
    background: `radial-gradient(circle at ${x}% ${y}%, rgba(255,255,255,.28), transparent 45%), ` +
      `radial-gradient(circle at ${100 - x}% ${100 - y}%, rgba(0,0,0,.35), transparent 50%), ` +
      `linear-gradient(${angle}deg, ${a}, ${b})`,
    color: a,
  };
}

export default function Cover({ seed, size = 48, radius = 4, className = "" }) {
  const icon = typeof size === "number" ? Math.max(14, Math.round(size * 0.36)) : 56;
  return (
    <div className={`cover ${className}`} aria-hidden="true"
      style={{ ...coverStyle(seed), width: size, height: size, borderRadius: radius }}>
      <svg viewBox="0 0 24 24" width={icon} height={icon}>
        <path fill="rgba(255,255,255,.85)" d="M9 18.5V6.2l10-2.2v11.6a2.9 2.9 0 1 1-1.6-2.6V7.1L10.6 8.6v9.9A2.9 2.9 0 1 1 9 18.5z" />
      </svg>
    </div>
  );
}
