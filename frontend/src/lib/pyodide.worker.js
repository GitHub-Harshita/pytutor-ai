/* Runs student Python code in WebAssembly (Pyodide), inside a module Web Worker.
 *
 * Why in the browser and not on our server?
 *  - Safety: untrusted code never touches the backend.
 *  - Cost: no sandbox containers to run; Cloud Run stays tiny.
 *  - The main thread kills this worker if code runs too long (infinite loops).
 *
 * The runtime is self-hosted from /pyodide/ (copied out of node_modules by scripts/copy-pyodide.mjs).
 */
const INDEX_URL = new URL("/pyodide/", self.location.origin).href;

const HARNESS = `
import sys, io, traceback

def _clean_tb(exc):
    # show only frames from the student's own code
    te = traceback.TracebackException.from_exception(exc)
    te.stack = traceback.StackSummary.from_list([f for f in te.stack if f.filename == "main.py"])
    return "".join(te.format()).strip()

def _make_input(buf, stdin_text):
    lines = iter(stdin_text.split("\\n")) if stdin_text else iter(())
    def _input(prompt=""):
        buf.write(str(prompt))
        try:
            value = next(lines)
        except StopIteration:
            raise EOFError("input() needs a value - type it in the Input box") from None
        buf.write(value + "\\n")
        return value
    return _input

def run_code(code, stdin_text="", files=None):
    buf = io.StringIO()
    g = {"__name__": "__main__", "input": _make_input(buf, stdin_text)}
    old = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = buf
    error = None
    try:
        exec(compile(code, "main.py", "exec"), g)
    except SystemExit:
        pass
    except BaseException as e:
        error = _clean_tb(e)
    finally:
        sys.stdout, sys.stderr = old
    return {"output": buf.getvalue(), "error": error}

def run_tests(code, tests):
    results = []
    for t in tests:
        g = {"__name__": "__main__", "input": _make_input(io.StringIO(), "")}
        buf = io.StringIO()
        old = sys.stdout, sys.stderr
        error = None
        try:
            sys.stdout = sys.stderr = io.StringIO()   # ignore prints from the student's own demo calls
            exec(compile(code, "main.py", "exec"), g)
            sys.stdout = sys.stderr = buf
            exec(compile(t["code"], "test", "exec"), g)
        except BaseException as e:
            error = _clean_tb(e) or f"{type(e).__name__}: {e}"
        finally:
            sys.stdout, sys.stderr = old
        out = buf.getvalue()
        norm = lambda s: "\\n".join(line.rstrip() for line in s.strip("\\n").split("\\n"))
        results.append({
            "name": t["name"], "expected": t["expected"], "output": out,
            "passed": error is None and norm(out) == norm(t["expected"]), "error": error,
        })
    return results
`;

let pyodide = null;
const ready = (async () => {
  const { loadPyodide } = await import(/* @vite-ignore */ `${INDEX_URL}pyodide.mjs`);
  pyodide = await loadPyodide({ indexURL: INDEX_URL });
  pyodide.runPython(HARNESS);
  self.postMessage({ type: "ready" });
})().catch((e) => self.postMessage({ type: "fatal", error: String(e) }));

self.onmessage = async ({ data }) => {
  await ready;
  const { id, kind } = data;
  try {
    let result;
    if (kind === "run") {
      const fn = pyodide.globals.get("run_code");
      const py = fn(data.code, data.stdin || "");
      result = py.toJs({ dict_converter: Object.fromEntries });
      py.destroy();
      fn.destroy();
    } else {
      const fn = pyodide.globals.get("run_tests");
      const py = fn(data.code, pyodide.toPy(data.tests));
      result = py.toJs({ dict_converter: Object.fromEntries });
      py.destroy();
      fn.destroy();
    }
    self.postMessage({ type: "result", id, result });
  } catch (e) {
    self.postMessage({ type: "result", id, result: { output: "", error: String(e) } });
  }
};
