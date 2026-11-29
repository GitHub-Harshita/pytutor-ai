// Ms. Aanya: illustrated portrait with live lip sync and blinking.
//
// The portrait is a static image (public/avatar/aanya.webp, 512x512, transparent background).
// On top of it, in the same 512x512 coordinate space, we draw:
//   - an animated mouth, driven frame-by-frame by lib/lipsync (no React re-renders: we
//     write SVG attributes directly through refs at 60 fps),
//   - two eyelids that close briefly every few seconds (pure CSS).
// When she is silent the overlay fades out and the original smile shows.
import { useEffect, useId, useRef } from "react";
import { lipSync, type MouthState } from "../lib/lipsync";

// Landmarks measured on aanya.webp (512x512). If you swap the image, update these.
// The painted lips (measured on aanya.webp): corners at (212, 325) and (302, 325), mouth line
// dipping to y=331 in the middle, upper lip top at ~319, lower lip bottom at ~346.
// The talking mouth is made from these painted lips themselves (moved and stretched), never
// from a drawn colour, so her lipstick looks exactly the same on every screen.
const MOUTH = { cx: 257, corner: 325, half: 45, line: 331, top: 318.5, bottom: 346 };
const ctrl = (peak: number) => 2 * peak - MOUTH.corner; // quadratic control point for a curve peaking at `peak`
// Each eye carries its own lid colours: light comes from her left (our right), so the
// left lid sits in shade. Colours sampled from the skin around each eye.
const EYES = [
  { cx: 189.5, cy: 239, rx: 29, ry: 22.5, lid: ["#ad7962", "#c18a6e", "#a46c56"], crease: "#8f5a45" },
  { cx: 317, cy: 239, rx: 30.5, ry: 22.5, lid: ["#cc9474", "#dca383", "#bd8467"], crease: "#a66d53" },
];

// The painted smile is hidden by a patch of her own chin skin, cloned upward, so the
// lighting gradient across the face matches exactly (a flat colour shows as a smudge).
// dx nudges the source left so the right edge never samples the braid.
const SKIN_PATCH = { cx: 255, cy: 330, rx: 66, ry: 19, dx: 6, dy: 30 };

const VIEWBOX = {
  bust: "0 0 512 512", // head and shoulders
  portrait: "70 56 372 372", // face + neck, for the tutor card (mouth big enough to read)
  face: "118 118 274 274", // tight crop, for small chat bubbles
} as const;

type Eye = (typeof EYES)[number];
const lidEdgeY = (e: Eye) => e.cy + e.ry * 0.35; // where the lid edge meets the eye corners
const lidPath = (e: Eye) => {
  const x0 = e.cx - e.rx - 3;
  const x1 = e.cx + e.rx + 3;
  return `M${x0} ${e.cy - e.ry - 2} L${x1} ${e.cy - e.ry - 2} L${x1} ${lidEdgeY(e)} Q${e.cx} ${e.cy + e.ry + 8} ${x0} ${lidEdgeY(e)} Z`;
};
const lashPath = (e: Eye) => `M${e.cx - e.rx - 3} ${lidEdgeY(e)} Q${e.cx} ${e.cy + e.ry + 8} ${e.cx + e.rx + 3} ${lidEdgeY(e)}`;
const lidCreasePath = (e: Eye) => `M${e.cx - e.rx * 0.8} ${e.cy - e.ry * 0.1} Q${e.cx} ${e.cy + e.ry * 0.55} ${e.cx + e.rx * 0.8} ${e.cy - e.ry * 0.1}`;

function mouthShape(m: MouthState) {
  const { cx, corner, half, line } = MOUTH;
  const sx = (0.82 + 0.18 * m.wide) * (1 - 0.3 * m.round); // horizontal stretch, 1 at rest
  const o = 26 * m.open; // how far the lower lip drops
  const lift = 0.15 * o; // the upper lip rises a little too
  const top = half * sx; // half-width of the upper lip
  const bot = Math.max(half * 0.4, top - 0.65 * o); // the dropped lower lip narrows, like a real jaw
  const stretch = (w: number, dy: number) => `translate(${cx * (1 - w / half)} ${dy}) scale(${w / half} 1)`;
  // the opening: its top edge is the upper lip's mouth line, its bottom edge the lower lip's
  const up = corner - lift;
  const down = corner + o;
  return {
    l: cx - top,
    r: cx + top,
    o,
    lift,
    upper: stretch(top, -lift),
    lower: stretch(bot, o),
    cavity:
      o > 0.6
        ? `M${cx - top + 3} ${up} Q${cx} ${2 * (line - lift) - up} ${cx + top - 3} ${up} Q${cx + top - 1} ${up + 0.6 * (down - up)} ${cx + bot} ${down}` +
          ` Q${cx} ${2 * (line + o) - down} ${cx - bot} ${down} Q${cx - top + 1} ${up + 0.6 * (down - up)} ${cx - top + 3} ${up} Z`
        : `M${cx} ${line} Z`,
  };
}

// Her painted lips, in image coordinates (they only get stretched and moved).
const { cx: MX, corner: MC, half: MH, line: ML, top: MT, bottom: MB } = MOUTH;
const UPPER_LIP = `M${MX - MH} ${MC} Q${MX} ${ctrl(MT)} ${MX + MH} ${MC} L${MX + MH} ${MC + 1.5} Q${MX} ${ctrl(ML + 1.5)} ${MX - MH} ${MC + 1.5} Z`;
const LOWER_LIP = `M${MX - MH} ${MC - 1} Q${MX} ${ctrl(ML - 1.5)} ${MX + MH} ${MC - 1} L${MX + MH} ${MC} Q${MX} ${ctrl(MB)} ${MX - MH} ${MC} Z`;

export function Avatar({
  size = 72,
  live = false,
  speaking = false,
  crop = "bust",
}: {
  size?: number;
  /** animate the mouth with lip sync (only the main tutor portrait needs this) */
  live?: boolean;
  speaking?: boolean;
  crop?: keyof typeof VIEWBOX;
}) {
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const mouthGroup = useRef<SVGGElement>(null);
  const upperRef = useRef<SVGImageElement>(null);
  const lowerRef = useRef<SVGImageElement>(null);
  const cavityRef = useRef<SVGPathElement>(null);
  const clipRef = useRef<SVGPathElement>(null);
  const teethRef = useRef<SVGRectElement>(null);
  const tongueRef = useRef<SVGEllipseElement>(null);

  useEffect(() => {
    if (!live) return;
    return lipSync.subscribe((m) => {
      const g = mouthGroup.current;
      if (!g) return;
      g.setAttribute("opacity", m.active.toFixed(3));
      if (m.active < 0.01) return;
      const p = mouthShape(m);
      upperRef.current?.setAttribute("transform", p.upper);
      lowerRef.current?.setAttribute("transform", p.lower);
      cavityRef.current?.setAttribute("d", p.cavity);
      clipRef.current?.setAttribute("d", p.cavity);
      const teeth = teethRef.current;
      if (teeth) {
        teeth.setAttribute("x", String(p.l + 10));
        teeth.setAttribute("y", String(MOUTH.line - p.lift - 3));
        teeth.setAttribute("width", String(Math.max(0, p.r - p.l - 20)));
        teeth.setAttribute("height", String(Math.min(5, p.o * 0.3) + 3));
      }
      const tongue = tongueRef.current;
      if (tongue) {
        tongue.setAttribute("cy", String(MOUTH.line + p.o * 0.95));
        tongue.setAttribute("rx", String((p.r - p.l) * 0.26));
        tongue.setAttribute("ry", String(Math.max(0, p.o * 0.5)));
      }
    });
  }, [live]);

  const rest = mouthShape({ open: 0, wide: 1, round: 0, active: 0 });

  return (
    <svg
      viewBox={VIEWBOX[crop]}
      width={size}
      height={size}
      role="img"
      aria-label="Ms. Aanya"
      className={`aanya${speaking ? " talking" : ""}`}
    >
      <defs>
        {EYES.map((e, i) => (
          <linearGradient id={`lid-${id}-${i}`} key={i} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={e.lid[0]} />
            <stop offset="0.55" stopColor={e.lid[1]} />
            <stop offset="1" stopColor={e.lid[2]} />
          </linearGradient>
        ))}
        {/* soft edges for the lip cut-outs, so they blend into the skin around them */}
        <filter id={`feather-${id}`} x="-20%" y="-50%" width="140%" height="200%">
          <feGaussianBlur stdDeviation="1.1" />
        </filter>
        <mask id={`upper-${id}`} maskUnits="userSpaceOnUse" x="0" y="0" width="512" height="512">
          <path d={UPPER_LIP} fill="#fff" filter={`url(#feather-${id})`} />
        </mask>
        <mask id={`lower-${id}`} maskUnits="userSpaceOnUse" x="0" y="0" width="512" height="512">
          <path d={LOWER_LIP} fill="#fff" filter={`url(#feather-${id})`} />
        </mask>
        <radialGradient id={`cavity-${id}`} cx="0.5" cy="0.25" r="0.75">
          <stop offset="0" stopColor="#2c0b0e" />
          <stop offset="1" stopColor="#5a1d20" />
        </radialGradient>
        <radialGradient id={`patchfade-${id}`}>
          <stop offset="0.72" stopColor="#fff" />
          <stop offset="1" stopColor="#000" />
        </radialGradient>
        <mask id={`patch-${id}`} maskUnits="userSpaceOnUse" x="0" y="0" width="512" height="512">
          <ellipse cx={SKIN_PATCH.cx} cy={SKIN_PATCH.cy} rx={SKIN_PATCH.rx} ry={SKIN_PATCH.ry} fill={`url(#patchfade-${id})`} />
        </mask>
        {/* render-like softness on the drawn lips, so they don't look vector-flat */}
        <filter id={`lipsoft-${id}`} x="-10%" y="-30%" width="120%" height="160%">
          <feGaussianBlur stdDeviation="0.7" />
        </filter>
        <clipPath id={`mouth-${id}`}>
          <path ref={clipRef} d={rest.cavity} />
        </clipPath>
        {EYES.map((e, i) => (
          <clipPath id={`eye-${id}-${i}`} key={i}>
            <ellipse cx={e.cx} cy={e.cy} rx={e.rx} ry={e.ry} />
          </clipPath>
        ))}
      </defs>

      <g className="aanya-body">
        <image href="/avatar/aanya.webp" x="0" y="0" width="512" height="512" />

        {/* eyelids: closed only for a moment during each blink */}
        {EYES.map((e, i) => (
          <g key={i} clipPath={`url(#eye-${id}-${i})`}>
            <g className="aanya-lid">
              {/* lid with a curved lower edge, so a closed eye reads as a soft downward arc */}
              <path d={lidPath(e)} fill={`url(#lid-${id}-${i})`} />
              <path d={lidCreasePath(e)} fill="none" stroke={e.crease} strokeOpacity="0.5" strokeWidth="1.6" />
              <path d={lashPath(e)} fill="none" stroke="#1e0e08" strokeWidth="4" strokeLinecap="round" />
            </g>
          </g>
        ))}

        {live && (
          <g ref={mouthGroup} opacity="0">
            {/* skin patch hides the painted smile underneath while the animated mouth shows */}
            <image
              href="/avatar/aanya.webp"
              x={SKIN_PATCH.dx}
              y={-SKIN_PATCH.dy}
              width="512"
              height="512"
              mask={`url(#patch-${id})`}
            />
            {/* her own painted lips: the upper one stretched and lifted, the lower one dropped */}
            <image ref={upperRef} href="/avatar/aanya.webp" width="512" height="512" transform={rest.upper} mask={`url(#upper-${id})`} />
            <image ref={lowerRef} href="/avatar/aanya.webp" width="512" height="512" transform={rest.lower} mask={`url(#lower-${id})`} />
            <g filter={`url(#lipsoft-${id})`}>
              <path ref={cavityRef} d={rest.cavity} fill={`url(#cavity-${id})`} />
              <g clipPath={`url(#mouth-${id})`}>
                <rect ref={teethRef} x={rest.l} y={MOUTH.line - 2} width={rest.r - rest.l} height="0" rx="3" fill="#e9ded6" />
                <ellipse ref={tongueRef} cx={MOUTH.cx} cy={MOUTH.line} rx="0" ry="0" fill="#b3504c" />
              </g>
            </g>
          </g>
        )}
      </g>
    </svg>
  );
}
