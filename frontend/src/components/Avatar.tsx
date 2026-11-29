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
const MOUTH = { cx: 255, cy: 328, width: 92 };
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

function mouthPaths(m: MouthState) {
  const { cx, cy, width } = MOUTH;
  const w = width * (0.82 + 0.18 * m.wide) * (1 - 0.3 * m.round);
  const l = cx - w / 2;
  const r = cx + w / 2;
  const openH = 30 * m.open;
  const up = 8 + 2 * m.round; // upper-lip thickness
  const low = 8 + openH; // how far the lower lip drops
  // quadratic control points sit at 2x the peak offset so the curve peaks at the offset itself
  const outer = `M${l} ${cy} Q${cx} ${cy - up * 2.2} ${r} ${cy} Q${cx} ${cy + low * 2} ${l} ${cy} Z`;
  const inset = 5 + 2 * m.round;
  const inner =
    openH > 0.8
      ? `M${l + inset} ${cy + 1} Q${cx} ${cy - up * 0.6} ${r - inset} ${cy + 1} Q${cx} ${cy + 2 + openH * 2} ${l + inset} ${cy + 1} Z`
      : `M${cx} ${cy} Z`;
  return { outer, inner, l, r, openH };
}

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
  const outerRef = useRef<SVGPathElement>(null);
  const innerRef = useRef<SVGPathElement>(null);
  const shadeRef = useRef<SVGPathElement>(null);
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
      const p = mouthPaths(m);
      outerRef.current?.setAttribute("d", p.outer);
      shadeRef.current?.setAttribute("d", p.outer);
      innerRef.current?.setAttribute("d", p.inner);
      clipRef.current?.setAttribute("d", p.inner);
      const teeth = teethRef.current;
      if (teeth) {
        teeth.setAttribute("x", String(p.l));
        teeth.setAttribute("width", String(p.r - p.l));
        teeth.setAttribute("height", String(Math.min(7, p.openH * 0.45)));
      }
      const tongue = tongueRef.current;
      if (tongue) {
        tongue.setAttribute("cy", String(MOUTH.cy + 2 + p.openH * 1.7));
        tongue.setAttribute("rx", String((p.r - p.l) * 0.26));
        tongue.setAttribute("ry", String(Math.max(0, p.openH * 0.55)));
      }
    });
  }, [live]);

  const rest = mouthPaths({ open: 0, wide: 1, round: 0, active: 0 });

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
        {/* lips: darker upper lip, fuller lower lip, picked up from the painted smile */}
        <linearGradient id={`lip-${id}`} x1="0" y1="0" x2="0" y2="1">
          {/* sampled from the painted lips, so her lipstick doesn't change when she talks */}
          <stop offset="0" stopColor="#d47c6a" />
          <stop offset="0.45" stopColor="#cc6e5e" />
          <stop offset="1" stopColor="#da7c6c" />
        </linearGradient>
        <linearGradient id={`lipshade-${id}`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#000" stopOpacity="0.1" />
          <stop offset="0.45" stopColor="#000" stopOpacity="0" />
          <stop offset="1" stopColor="#fff" stopOpacity="0.2" />
        </linearGradient>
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
          <feGaussianBlur stdDeviation="0.6" />
        </filter>
        <clipPath id={`mouth-${id}`}>
          <path ref={clipRef} d={rest.inner} />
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
            <g filter={`url(#lipsoft-${id})`}>
              <path ref={outerRef} d={rest.outer} fill={`url(#lip-${id})`} />
              <path ref={shadeRef} d={rest.outer} fill={`url(#lipshade-${id})`} />
              <path ref={innerRef} d={rest.inner} fill={`url(#cavity-${id})`} />
              <g clipPath={`url(#mouth-${id})`}>
                <rect ref={teethRef} x={rest.l} y={MOUTH.cy - 1} width={rest.r - rest.l} height="0" rx="2" fill="#efe6df" />
                <ellipse ref={tongueRef} cx={MOUTH.cx} cy={MOUTH.cy} rx="0" ry="0" fill="#b3504c" />
              </g>
            </g>
          </g>
        )}
      </g>
    </svg>
  );
}
