import { useEffect, useState } from "react";
import { api } from "../api";
import { runPython, runTests, warmUp } from "../lib/python";
import { speak } from "../lib/speech";
import { useApp } from "../store";
import type { CodeReview, Problem, TestResult } from "../types";
import { CodeEditor } from "./CodeEditor";
import { Modal } from "./Modal";

const DRAFT_KEY = (id: string) => `pytutor.draft.${id}`;
const loadDraft = (p: Problem) => {
  try {
    return localStorage.getItem(DRAFT_KEY(p.id)) ?? p.starter;
  } catch {
    return p.starter;
  }
};

function Workspace({ problem }: { problem: Problem }) {
  const { refreshProgress, toast } = useApp();
  const [code, setCode] = useState(() => loadDraft(problem));
  const [results, setResults] = useState<TestResult[] | null>(null);
  const [runOut, setRunOut] = useState<{ output: string; error: string | null } | null>(null);
  const [review, setReview] = useState<CodeReview | null>(null);
  const [busy, setBusy] = useState<null | "run" | "test" | "review">(null);
  const [hints, setHints] = useState(0);

  useEffect(() => {
    try {
      localStorage.setItem(DRAFT_KEY(problem.id), code);
    } catch {
      /* drafts are a convenience only */
    }
  }, [code, problem.id]);

  const run = async () => {
    setBusy("run");
    setResults(null);
    setRunOut(await runPython(code));
    setBusy(null);
  };

  const test = async () => {
    setBusy("test");
    setRunOut(null);
    setReview(null);
    const r = await runTests(code, problem.tests);
    setResults(r);
    try {
      const sub = await api.submitPractice(problem.id, code, r);
      toast(sub.message, sub.solved ? "good" : "info");
      if (sub.solved) speak(`Shabaash! You solved ${problem.title}.`);
      refreshProgress();
    } catch {
      /* results still shown locally */
    }
    setBusy(null);
  };

  const askReview = async () => {
    setBusy("review");
    const r = results ?? (await runTests(code, problem.tests));
    setResults(r);
    try {
      setReview(await api.reviewPractice(problem.id, code, r));
    } catch (e) {
      toast((e as Error).message, "bad");
    }
    setBusy(null);
  };

  const passed = results?.filter((r) => r.passed).length ?? 0;

  return (
    <div className="workspace">
      <div className="problem-desc">
        <h3>{problem.title}</h3>
        {problem.description}
      </div>
      <div className="editor-frame">
        <div className="editor-bar">
          <span>main.py</span>
          <span className="grow" />
          <button className="btn btn-chalk btn-sm" onClick={() => setCode(problem.starter)}>
            Reset code
          </button>
        </div>
        <CodeEditor value={code} onChange={setCode} height={300} onRun={test} />
      </div>
      <div className="row">
        <button className="btn btn-go" onClick={test} disabled={!!busy}>
          {busy === "test" ? <span className="spinner" /> : null} Check my solution
        </button>
        <button className="btn btn-quiet" onClick={run} disabled={!!busy}>
          Just run it
        </button>
        <button className="btn btn-quiet" onClick={askReview} disabled={!!busy}>
          {busy === "review" ? <span className="spinner" /> : null} Ask Ms. Aanya to review
        </button>
        <button className="btn btn-quiet" onClick={() => setHints((h) => Math.min(h + 1, problem.hints.length))} disabled={hints >= problem.hints.length}>
          {hints === 0 ? "Show a hint" : hints < problem.hints.length ? "Another hint" : "No more hints"}
        </button>
      </div>
      {hints > 0 && (
        <div className="review">
          {problem.hints.slice(0, hints).map((h) => (
            <div className="hint" key={h}>
              {h}
            </div>
          ))}
        </div>
      )}
      {runOut && (
        <pre className="out-terminal" style={{ minHeight: 80 }}>
          {runOut.output || (!runOut.error && "(no output)")}
          {runOut.error && <span className="err">{runOut.error}</span>}
        </pre>
      )}
      {results && (
        <div className="tests" aria-live="polite">
          <b>
            {passed} of {results.length} tests passed
          </b>
          {results.map((r) => (
            <div key={r.name} className={`test-row ${r.passed ? "pass" : "fail"}`}>
              {r.passed ? "✓" : "✗"} {r.name}
              {!r.passed && (
                <pre>
                  {r.error ? r.error : `expected:\n${r.expected}\n\nyour output:\n${r.output || "(nothing printed)"}`}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}
      {review && (
        <div className="review" aria-live="polite">
          <h4>
            Review:{" "}
            {review.verdict === "correct" ? "looks great" : review.verdict === "almost" ? "almost there" : "needs some work"}
          </h4>
          <p>{review.summary}</p>
          {review.strengths.length > 0 && (
            <ul>
              {review.strengths.map((s) => (
                <li key={s}>{s}</li>
              ))}
            </ul>
          )}
          {review.issues.length > 0 && (
            <ul>
              {review.issues.map((i, k) => (
                <li key={k}>
                  {i.line ? <b>Line {i.line}: </b> : null}
                  {i.message}
                </li>
              ))}
            </ul>
          )}
          <div className="hint">{review.hint}</div>
          {review.complexity_note && <p className="muted">{review.complexity_note}</p>}
        </div>
      )}
    </div>
  );
}

export function PracticeModal() {
  const { problems, progress, openModal } = useApp();
  const solved = new Set(progress?.solved_problems ?? []);
  const [selected, setSelected] = useState<string>(() => problems.find((p) => !solved.has(p.id))?.id ?? problems[0]?.id);
  const problem = problems.find((p) => p.id === selected);
  useEffect(warmUp, []);

  return (
    <Modal title={`Practice problems (${solved.size} of ${problems.length} solved)`} onClose={() => openModal(null)}>
      <div className="practice">
        <div className="problem-list" role="list">
          {problems.map((p) => (
            <button key={p.id} className="problem-item" aria-current={p.id === selected} onClick={() => setSelected(p.id)}>
              <span className="t">
                {p.title}
                {solved.has(p.id) && <span className="solved-tick" aria-label="solved">✓</span>}
              </span>
              <span className="m">
                <span className={`badge ${p.difficulty}`}>{p.difficulty}</span>
              </span>
            </button>
          ))}
        </div>
        {problem && <Workspace key={problem.id} problem={problem} />}
      </div>
    </Modal>
  );
}
