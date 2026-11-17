import { useEffect, useState } from "react";
import { onPyStatus, runPython, warmUp, type PyStatus } from "../lib/python";
import { ask } from "../lib/tutor";
import { useApp } from "../store";
import type { RunResult } from "../types";
import { CodeEditor } from "./CodeEditor";
import { Modal } from "./Modal";

const TEMPLATES: { name: string; code: string; stdin?: string }[] = [
  { name: "Hello", code: 'print("Hello, World!")\nprint("Namaste India!")' },
  { name: "Input", code: 'name = input("Your name: ")\nage = int(input("Your age: "))\nprint(f"{name}, in 5 years you will be {age + 5}")', stdin: "Priya\n15" },
  { name: "Loop", code: "for i in range(1, 6):\n    print(f\"{i} x 7 = {i * 7}\")" },
  { name: "Function", code: 'def greet(name):\n    return f"Hello, {name}!"\n\nprint(greet("Arjun"))' },
  { name: "Dictionary", code: 'marks = {"maths": 92, "science": 88, "english": 79}\nfor subject, score in marks.items():\n    print(f"{subject:<8} {score}")\nprint("Average:", sum(marks.values()) / len(marks))' },
];

export function CompilerModal() {
  const { compilerSeed, openModal } = useApp();
  const [code, setCode] = useState(compilerSeed?.code ?? TEMPLATES[0].code);
  const [stdin, setStdin] = useState(compilerSeed?.stdin ?? "");
  const [result, setResult] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);
  const [status, setStatus] = useState<PyStatus>("idle");

  useEffect(() => {
    warmUp();
    return onPyStatus(setStatus);
  }, []);

  const run = async () => {
    setRunning(true);
    setResult(await runPython(code, stdin));
    setRunning(false);
  };

  const explainError = () => {
    if (!result?.error) return;
    openModal(null);
    ask(`My code gives an error. Please explain it simply and help me fix it.\n\n\`\`\`python\n${code}\n\`\`\`\n\nError:\n\`\`\`\n${result.error}\n\`\`\``);
  };

  return (
    <Modal title="Python playground" onClose={() => openModal(null)}>
      <div className="templates">
        {TEMPLATES.map((t) => (
          <button
            key={t.name}
            className="btn btn-quiet btn-sm"
            onClick={() => {
              setCode(t.code);
              setStdin(t.stdin ?? "");
              setResult(null);
            }}
          >
            {t.name}
          </button>
        ))}
      </div>
      <div className="compiler">
        <div style={{ display: "grid", gap: 12, minWidth: 0 }}>
          <div className="editor-frame">
            <div className="editor-bar">
              <span>main.py (runs in your browser)</span>
              <span className="grow" />
              <button className="btn btn-marigold btn-sm" onClick={run} disabled={running}>
                {running ? <span className="spinner" /> : "Run"}
              </button>
            </div>
            <CodeEditor value={code} onChange={setCode} height={320} onRun={run} />
          </div>
          <div>
            <label className="field-label" htmlFor="stdin">
              Input for input(): one value per line
            </label>
            <textarea id="stdin" className="stdin" value={stdin} onChange={(e) => setStdin(e.target.value)} placeholder={"Priya\n15"} />
          </div>
        </div>
        <div style={{ display: "grid", gap: 8, alignContent: "start" }}>
          <span className="field-label">
            Output{" "}
            <span className="muted">
              {status === "loading" ? "(loading Python, the first run takes a few seconds)" : status === "ready" ? "(Ctrl or Cmd + Enter runs it)" : ""}
            </span>
          </span>
          <pre className="out-terminal" aria-live="polite">
            {result ? (
              <>
                {result.output}
                {result.error && <span className="err">{result.error}</span>}
                {!result.output && !result.error && "(no output)"}
              </>
            ) : (
              "Press Run to see the output here."
            )}
          </pre>
          {result?.error && (
            <button className="btn btn-quiet" onClick={explainError}>
              Ask Ms. Aanya about this error
            </button>
          )}
        </div>
      </div>
    </Modal>
  );
}
