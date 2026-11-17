// Monaco (the VS Code editor), themed as the chalkboard.
// Bundled with the app (no CDN) and only downloaded when the practice/playground modal opens.
import Editor, { loader, type BeforeMount } from "@monaco-editor/react";
import { monaco } from "../lib/monaco";

loader.config({ monaco });

const defineChalk: BeforeMount = (monaco) => {
  monaco.editor.defineTheme("chalk", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "comment", foreground: "8fa69b", fontStyle: "italic" },
      { token: "keyword", foreground: "f5b940" },
      { token: "string", foreground: "9ff0c2" },
      { token: "number", foreground: "ffb3a7" },
    ],
    colors: {
      "editor.background": "#16241f",
      "editor.lineHighlightBackground": "#1e3029",
      "editorLineNumber.foreground": "#5d7569",
      "editorCursor.foreground": "#f2a91f",
      "editor.selectionBackground": "#2c4239",
    },
  });
};

export function CodeEditor({
  value,
  onChange,
  height = 280,
  onRun,
}: {
  value: string;
  onChange: (v: string) => void;
  height?: number | string;
  onRun?: () => void;
}) {
  return (
    <Editor
      height={height}
      language="python"
      theme="chalk"
      value={value}
      beforeMount={defineChalk}
      onChange={(v) => onChange(v ?? "")}
      onMount={(editor, monaco) => {
        if (onRun) editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, onRun);
      }}
      loading={<div style={{ padding: 16, color: "#8fa69b", fontFamily: "var(--font-code)" }}>Loading editor…</div>}
      options={{
        fontFamily: "JetBrains Mono, monospace",
        fontSize: 14,
        minimap: { enabled: false },
        scrollBeyondLastLine: false,
        tabSize: 4,
        insertSpaces: true,
        padding: { top: 12, bottom: 12 },
        lineNumbersMinChars: 3,
        automaticLayout: true,
        wordWrap: "on",
        renderLineHighlight: "line",
        scrollbar: { alwaysConsumeMouseWheel: false },
      }}
    />
  );
}
