// The assistant's mark, as in the Streamlit app (app/dock.py): Material's "auto_awesome" sparkle, on a disc inside a
// slowly turning gradient ring with soft waves going out (faster while it answers, still and grey when models are
// off). The same mark on the closed dock's round button, the open dock's header and the top bar's Agent button.
import type { CSSProperties } from "react";

/** Material Symbols "auto_awesome" (24px grid), drawn in currentColor or the gradient. */
export function Sparkle({ size = 18, gradient = false, style }: { size?: number; gradient?: boolean; style?: CSSProperties }) {
  const id = gradient ? "pm-ai-grad" : undefined;
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" style={style}>
      {gradient && (
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="var(--accent)" />
            <stop offset="1" stopColor="var(--ai-violet)" />
          </linearGradient>
        </defs>
      )}
      <path
        fill={gradient ? `url(#${id})` : "currentColor"}
        d="M19 9l1.25-2.75L23 5l-2.75-1.25L19 1l-1.25 2.75L15 5l2.75 1.25L19 9zm-7.5.5L9 4 6.5 9.5 1 12l5.5 2.5L9 20l2.5-5.5L17 12l-5.5-2.5zM19 15l-1.25 2.75L15 19l2.75 1.25L19 23l1.25-2.75L23 19l-2.75-1.25L19 15z"
      />
    </svg>
  );
}

/** The avatar: the sparkle on a disc in a turning ring, with waves. `on`: models ready; `busy`: answering. */
export function AiAvatar({ size = 34, on = true, busy = false, dot = true }: { size?: number; on?: boolean; busy?: boolean; dot?: boolean }) {
  return (
    <span className={`ai-avatar${on ? " on" : ""}${busy ? " busy" : ""}`} style={{ width: size, height: size }}>
      <span className="wave" />
      <span className="wave" />
      <Sparkle size={Math.round(size * 0.55)} gradient />
      {dot && <i />}
    </span>
  );
}

/** The voice mark (round 2 item 9): small vertical bars, the audio waveform voice agents use, never a telephone.
 *  `live`: a call is on, the bars move as a level meter does. */
export function VoiceBars({ size = 16, live = false }: { size?: number; live?: boolean }) {
  const bars = [[3, 9, 6], [7.5, 5, 14], [12, 2, 20], [16.5, 6, 12], [21, 9.5, 5]];
  return (
    <svg className={`vbars${live ? " live" : ""}`} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      {bars.map(([x, y, h], i) => (
        <rect key={i} x={x - 1.1} y={y} width={2.2} height={h} rx={1.1} fill="currentColor" style={{ ["--i" as string]: i }} />
      ))}
    </svg>
  );
}
