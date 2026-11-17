// Code lessons: line-by-line "chalk" walkthrough with narration, then a real run in the browser.
import { Highlight, type PrismTheme } from "prism-react-renderer";
import { useEffect, useRef, useState } from "react";
import { runPython, warmUp } from "../lib/python";
import { speak, stopSpeaking } from "../lib/speech";
import { useApp, useSettings } from "../store";
import type { Lesson, RunResult } from "../types";
import { IconPause, IconPlay, IconRestart, IconStep } from "./Icons";

export const chalkTheme: PrismTheme = {
  plain: { color: "#e8efe9", backgroundColor: "transparent" },
  styles: [
    { types: ["comment"], style: { color: "#8fa69b", fontStyle: "italic" } },
    { types: ["keyword", "boolean"], style: { color: "#f5b940" } },
    { types: ["string"], style: { color: "#9ff0c2" } },
    { types: ["number"], style: { color: "#ffb3a7" } },
    { types: ["function", "builtin"], style: { color: "#a9c4ff" } },
    { types: ["operator", "punctuation"], style: { color: "#c9d6cf" } },
  ],
};

export function Chalkboard({ lesson }: { lesson: Lesson }) {
  const code = lesson.code!;
  const lines = code.source.split("\n");
  const [step, setStep] = useState(-1); // index of the line being explained
  const [playing, setPlaying] = useState(false);
  const [run, setRun] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);
  const finished = step >= lines.length - 1;
  const { completeLesson, openModal } = useApp();
  const tts = useSettings((s) => s.tts);
  const playToken = useRef(0);

  // Reset when the lesson changes; stop any narration still going.
  useEffect(() => {
    setStep(-1);
    setPlaying(false);
    setRun(null);
    warmUp();
    return () => {
      playToken.current++;
      stopSpeaking();
    };
  }, [lesson.id]);

  // Playback loop: narrate the current line, then move on. A token cancels stale loops.
  useEffect(() => {
    if (!playing) return;
    const token = ++playToken.current;
    (async () => {
      let i = step;
      while (token === playToken.current) {
        i += 1;
        if (i >= lines.length) {
          setPlaying(false);
          await speak(code.outputExplanation);
          if (token === playToken.current) completeLesson(lesson.id);
          return;
        }
        setStep(i);
        const narration = code.narrations[i];
        const started = Date.now();
        if (narration) await speak(narration);
        // keep a readable pace when voice is off or the line is blank
        const minMs = narration ? (tts ? 300 : 1800) : 350;
        const wait = Math.max(0, minMs - (Date.now() - started));
        await new Promise((r) => setTimeout(r, wait));
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing]);

  const pause = () => {
    playToken.current++;
    setPlaying(false);
    stopSpeaking();
  };
  const next = () => {
    pause();
    const i = Math.min(step + 1, lines.length - 1);
    setStep(i);
    if (code.narrations[i]) speak(code.narrations[i]);
  };
  const restart = () => {
    pause();
    setStep(-1);
    setRun(null);
  };
  const execute = async () => {
    setRunning(true);
    setRun(await runPython(code.source, code.stdin ?? ""));
    setRunning(false);
  };

  const note = step >= 0 ? code.narrations[step] || "…" : code.summary;

  return (
    <div className="chalk-wrap">
      <header className="chalk-head">
        <h1>{lesson.title}</h1>
        <p>{lesson.explanation.split(". ").slice(0, 2).join(". ")}.</p>
      </header>
      <div className="chalkboard">
        <Highlight code={code.source} language="python" theme={chalkTheme}>
          {({ tokens, getTokenProps }) => (
            <div className="chalk-code" role="list" aria-label="Lesson code">
              {tokens.map((line, i) => (
                <div
                  role="listitem"
                  key={i}
                  className={`chalk-line${step === -1 || i <= step ? " shown" : ""}${i === step ? " current" : ""}`}
                  onClick={() => {
                    pause();
                    setStep(i);
                    if (code.narrations[i]) speak(code.narrations[i]);
                  }}
                >
                  <span className="ln">{i + 1}</span>
                  <code>
                    {line.map((token, k) => (
                      <span key={k} {...getTokenProps({ token })} />
                    ))}
                    {line.length === 1 && !line[0].content ? " " : null}
                  </code>
                </div>
              ))}
            </div>
          )}
        </Highlight>

        <div className="chalk-side">
          <div className="chalk-note" aria-live="polite">
            <small>{step >= 0 ? `Line ${step + 1}` : "What you'll learn"}</small>
            {note}
          </div>
          <div className="player">
            {playing ? (
              <button className="btn btn-chalk" onClick={pause}>
                <IconPause width={16} /> Pause
              </button>
            ) : (
              <button className="btn btn-marigold" onClick={() => setPlaying(true)} disabled={finished}>
                <IconPlay width={16} /> {step < 0 ? "Explain line by line" : "Continue"}
              </button>
            )}
            <button className="btn btn-chalk" onClick={next} disabled={finished} aria-label="Next line">
              <IconStep width={16} />
            </button>
            <button className="btn btn-chalk" onClick={restart} aria-label="Start over">
              <IconRestart width={16} />
            </button>
            <span className="step-count">
              {Math.max(step + 1, 0)}/{lines.length}
            </span>
          </div>

          <div className="terminal-label">
            <span>{run ? "Your run" : "Expected output"}</span>
            <span className="row">
              <button className="btn btn-chalk btn-sm" onClick={execute} disabled={running}>
                {running ? <span className="spinner" /> : "Run it"}
              </button>
              <button className="btn btn-chalk btn-sm" onClick={() => openModal("compiler", { code: code.source, stdin: code.stdin })}>
                Edit in playground
              </button>
            </span>
          </div>
          <pre className="terminal" aria-live="polite">
            {run ? (
              <>
                {run.output}
                {run.error && <span className="err">{run.error}</span>}
                {!run.output && !run.error && "(no output)"}
              </>
            ) : finished || step === -1 ? (
              code.output.join("\n")
            ) : (
              "Output appears when the walkthrough finishes."
            )}
          </pre>
          {code.stdin && !run && <p style={{ fontSize: "0.78rem", color: "var(--chalk-dim)" }}>This program reads input. The run uses: {code.stdin.split("\n").join(", ")}</p>}
        </div>
      </div>
    </div>
  );
}
