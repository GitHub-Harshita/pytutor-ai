// Welcome intro: Ms. Aanya appears large in the middle of the screen, waves and greets the
// learner (voice + typed captions + lip sync), then shrinks into her circular frame in the
// app: the tutor panel on desktop, the chat portrait or the topbar button on small screens.
//
// Shown once per sign-in (sessionStorage) and replayable from Settings.
import { useCallback, useEffect, useRef, useState } from "react";
import { lipSync } from "../lib/lipsync";
import { prefetchSpeech, speakWithLips, stopSpeaking, type SpeakResult } from "../lib/speech";
import { useApp } from "../store";
import { Avatar } from "./Avatar";

const SEEN_KEY = "pytutor.introSeen";

export function introSeen(): boolean {
  try {
    return sessionStorage.getItem(SEEN_KEY) === "1";
  } catch {
    return false;
  }
}
function markSeen(seen: boolean) {
  try {
    if (seen) sessionStorage.setItem(SEEN_KEY, "1");
    else sessionStorage.removeItem(SEEN_KEY);
  } catch {
    /* private mode: the intro may show again, that's fine */
  }
}
export const resetIntro = () => markSeen(false);

// Where she lands, in order of preference. Only targets actually on screen count.
const TARGETS = [".tutor .tutor-face", ".tutor-dock-face", ".chat-empty .avatar-circle", 'button[aria-label="Open Ms. Aanya panel"]'];
function findTarget(): HTMLElement | null {
  for (const sel of TARGETS) {
    for (const el of document.querySelectorAll<HTMLElement>(sel)) {
      const r = el.getBoundingClientRect();
      const visible = r.width > 0 && r.height > 0 && r.right > 0 && r.left < innerWidth && r.bottom > 0 && r.top < innerHeight;
      if (visible && getComputedStyle(el).display !== "none") return el;
    }
  }
  return null;
}

const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

type Phase = "enter" | "talk" | "collapse";

export function Intro({ onDone }: { onDone: () => void }) {
  const user = useApp((s) => s.user);
  const name = user?.name && user.name !== "Guest" ? user.name.split(" ")[0] : "";
  // What we show vs. what the voice reads ("Ms." is read as "Miss").
  const shown = `Hi${name ? ` ${name}` : ""}! My name is Ms. Aanya, your Python teacher. How may I help you today?`;
  const spoken = shown.replace("Ms.", "Miss");

  const [phase, setPhase] = useState<Phase>("enter");
  const [typed, setTyped] = useState(0);
  const [blocked, setBlocked] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);
  const hidden = useRef<HTMLElement | null>(null);
  const run = useRef(0); // bumps when the greeting restarts or the intro ends
  const closing = useRef(false);
  // the parent passes a fresh callback every render; keep ours stable so the intro never restarts
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  // Fetch her natural-voice greeting while she animates in, so she starts talking on cue.
  useEffect(() => {
    prefetchSpeech(spoken);
  }, [spoken]);

  // Hide the real frame while she's "out" of it, so she visibly lands back in it.
  useEffect(() => {
    const t = findTarget();
    if (t) {
      t.style.visibility = "hidden";
      hidden.current = t;
    }
    return () => {
      if (hidden.current) hidden.current.style.visibility = "";
    };
  }, []);

  // Typed captions follow the lip-sync clock, which follows the real voice when there is one.
  useEffect(() => {
    if (phase !== "talk") return;
    return lipSync.subscribe((m) => {
      const ratio = spoken.length ? lipSync.position() / spoken.length : 1;
      setTyped(Math.round(Math.min(1, ratio) * shown.length));
      setSpeaking(m.active > 0.5);
    });
  }, [phase, shown, spoken]);

  const collapse = useCallback(async () => {
    if (closing.current) return;
    closing.current = true;
    run.current++;
    stopSpeaking();
    setTyped(shown.length);
    setPhase("collapse");
    useApp.getState().setCaption(shown);

    const card = cardRef.current;
    const target = findTarget() ?? hidden.current;
    if (card && target && !reducedMotion()) {
      if (hidden.current && hidden.current !== target) hidden.current.style.visibility = "";
      target.style.visibility = "hidden";
      hidden.current = target;
      const a = card.getBoundingClientRect();
      const b = target.getBoundingClientRect();
      const dx = b.left + b.width / 2 - (a.left + a.width / 2);
      const dy = b.top + b.height / 2 - (a.top + a.height / 2);
      const s = Math.min(b.width, b.height) / a.width;
      const anim = card.animate(
        [
          { transform: "translate(0, 0) scale(1)" },
          { transform: `translate(${dx * 0.55}px, ${dy * 0.35}px) scale(${0.35 + s * 0.65}) rotate(-4deg)`, offset: 0.6 },
          { transform: `translate(${dx}px, ${dy}px) scale(${s})` },
        ],
        { duration: 900, easing: "cubic-bezier(.6,0,.2,1)", fill: "forwards" },
      );
      await anim.finished.catch(() => {});
    } else {
      await wait(280);
    }

    if (target) {
      target.style.visibility = "";
      target.classList.add("intro-landed");
      setTimeout(() => target.classList.remove("intro-landed"), 1100);
    }
    hidden.current = null;
    markSeen(true);
    doneRef.current();
  }, [shown]);

  const greet = useCallback(async () => {
    const my = ++run.current;
    setTyped(0);
    setPhase("talk");
    const result: SpeakResult = await speakWithLips(spoken);
    if (my !== run.current) return;
    setBlocked(result === "blocked");
    // linger a moment; longer if the browser blocked the voice so they can tap to hear it
    await wait(result === "blocked" ? 3200 : 900);
    if (my === run.current) collapse();
  }, [spoken, collapse]);

  // Entrance, then the greeting.
  useEffect(() => {
    const t = setTimeout(greet, reducedMotion() ? 50 : 650);
    return () => {
      clearTimeout(t);
      run.current++;
      stopSpeaking();
    };
  }, [greet]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && collapse();
    addEventListener("keydown", onKey);
    return () => removeEventListener("keydown", onKey);
  }, [collapse]);

  const hearHer = () => {
    setBlocked(false);
    greet(); // this click counts as the user gesture browsers need to play audio
  };

  return (
    <div className={`intro intro-${phase}`} role="dialog" aria-modal="true" aria-label="Welcome from Ms. Aanya">
      <button className="intro-skip" onClick={collapse}>
        Skip intro
      </button>
      <div className="intro-stage">
        <div className="intro-hero">
          <div ref={cardRef} className={`intro-face${speaking ? " speaking" : ""}`}>
            <Avatar live crop="portrait" size={280} speaking={speaking} />
          </div>
          <span className="intro-wave" aria-hidden="true">
            👋
          </span>
        </div>
        <div className="intro-text">
          <div className="intro-name">
            Ms. Aanya <span>· Your Python teacher</span>
          </div>
          <p className="intro-bubble" aria-live="polite">
            <span className="sr-only">{shown}</span>
            {phase === "talk" && typed === 0 && (
              <span className="intro-dots" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
            )}
            <span aria-hidden="true">
              {shown.slice(0, typed)}
              <span className="intro-ghost">{shown.slice(typed)}</span>
            </span>
          </p>
          <div className="intro-actions">
            {blocked && (
              <button className="btn btn-quiet" onClick={hearHer}>
                🔊 Tap to hear her
              </button>
            )}
            <button className="btn btn-primary" onClick={collapse}>
              Let's start
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
