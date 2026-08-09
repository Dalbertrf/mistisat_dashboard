const motors = [
  { id: "M1", gpio: "GPIO3", x: 76, y: 28 },
  { id: "M2", gpio: "GPIO4", x: 76, y: 72 },
  { id: "M3", gpio: "GPIO5", x: 24, y: 72 },
  { id: "M4", gpio: "GPIO2", x: 24, y: 28 }
];

export function MotorLayoutDiagram() {
  return (
    <div className="motor-layout" aria-label="Distribucion fisica de motores MISTISAT">
      <svg viewBox="0 0 100 100" role="img">
        <defs>
          <linearGradient id="bodyFill" x1="0" x2="1">
            <stop offset="0" stopColor="#101a25" />
            <stop offset="1" stopColor="#172434" />
          </linearGradient>
        </defs>
        <rect x="28" y="22" width="44" height="56" rx="3" fill="url(#bodyFill)" stroke="#52677a" strokeWidth="1.2" />
        <rect x="68" y="24" width="4" height="52" fill="#e53935" />
        <rect x="34" y="28" width="26" height="16" fill="#235dbe" stroke="#6ca3ff" strokeWidth="0.7" />
        <rect x="34" y="56" width="26" height="16" fill="#235dbe" stroke="#6ca3ff" strokeWidth="0.7" />
        <path d="M76 50h13" stroke="#ff4d4d" strokeWidth="2.5" strokeLinecap="round" />
        <path d="M89 50l-5-4v8z" fill="#ff4d4d" />
        <text x="88" y="43" textAnchor="middle" className="front-label">FRENTE</text>
        <text x="50" y="18" textAnchor="middle" className="axis-label">ARRIBA / PANEL</text>
        {motors.map((motor) => (
          <g key={motor.id}>
            <circle cx={motor.x} cy={motor.y} r="7" className="motor-dot" />
            <circle cx={motor.x} cy={motor.y} r="3.3" className="motor-core" />
            <text x={motor.x} y={motor.y - 11} textAnchor="middle" className="motor-id">{motor.id}</text>
            <text x={motor.x} y={motor.y + 17} textAnchor="middle" className="motor-meta">{motor.gpio}</text>
          </g>
        ))}
      </svg>
    </div>
  );
}
