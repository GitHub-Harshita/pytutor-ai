// Client for the Pyodide web worker (public/pyodide-worker.js).
import type { PracticeTest, RunResult, TestResult } from "../types";

const TIME_LIMIT_MS = 6000;

type Pending = { resolve: (v: unknown) => void; timer: number };

let worker: Worker | null = null;
let readyPromise: Promise<void> | null = null;
let seq = 0;
const pending = new Map<number, Pending>();
let statusListeners: ((s: PyStatus) => void)[] = [];
export type PyStatus = "idle" | "loading" | "ready" | "error";
let status: PyStatus = "idle";

function setStatus(s: PyStatus) {
  status = s;
  statusListeners.forEach((l) => l(s));
}

export function onPyStatus(fn: (s: PyStatus) => void) {
  statusListeners.push(fn);
  fn(status);
  return () => void (statusListeners = statusListeners.filter((l) => l !== fn));
}

function boot(): Promise<void> {
  if (readyPromise) return readyPromise;
  setStatus("loading");
  worker = new Worker(new URL("./pyodide.worker.js", import.meta.url), { type: "module" });
  readyPromise = new Promise((resolve, reject) => {
    worker!.onerror = (e) => {
      setStatus("error");
      readyPromise = null;
      worker?.terminate();
      worker = null;
      reject(new Error(e.message || "Python failed to load"));
    };
    worker!.onmessage = ({ data }) => {
      if (data.type === "ready") {
        setStatus("ready");
        resolve();
      } else if (data.type === "fatal") {
        setStatus("error");
        readyPromise = null;
        worker?.terminate();
        worker = null;
        reject(new Error(data.error));
      } else if (data.type === "result") {
        const p = pending.get(data.id);
        if (p) {
          clearTimeout(p.timer);
          pending.delete(data.id);
          p.resolve(data.result);
        }
      }
    };
  });
  return readyPromise;
}

/** Start downloading Python in the background (call when the user is likely to need it). */
export const warmUp = () => void boot().catch(() => {});

function restart() {
  worker?.terminate();
  worker = null;
  readyPromise = null;
  setStatus("idle");
}

async function call<T>(msg: Record<string, unknown>, onTimeout: () => T): Promise<T> {
  try {
    await boot();
  } catch {
    return onTimeout();
  }
  const id = ++seq;
  return new Promise<T>((resolve) => {
    const timer = window.setTimeout(() => {
      pending.delete(id);
      restart(); // the only way to stop an infinite loop is to kill the worker
      resolve(onTimeout());
    }, TIME_LIMIT_MS);
    pending.set(id, { resolve: resolve as (v: unknown) => void, timer });
    worker!.postMessage({ id, ...msg });
  });
}

const TIMEOUT_MSG = `Time limit exceeded (${TIME_LIMIT_MS / 1000}s). Is there an infinite loop? Check that your while-loop condition eventually becomes False.`;

export function runPython(code: string, stdin = ""): Promise<RunResult> {
  return call<RunResult>({ kind: "run", code, stdin }, () =>
    status === "error"
      ? { output: "", error: "Couldn't load Python in your browser. Check your internet connection and try again." }
      : { output: "", error: TIMEOUT_MSG, timedOut: true },
  );
}

export function runTests(code: string, tests: PracticeTest[]): Promise<TestResult[]> {
  return call<TestResult[]>({ kind: "test", code, tests }, () =>
    tests.map((t) => ({ name: t.name, expected: t.expected, output: "", passed: false, error: TIMEOUT_MSG })),
  );
}
