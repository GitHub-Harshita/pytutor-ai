// The slim Monaco entry points aren't in the package's type exports; borrow the main types.
declare module "monaco-editor/editor/editor.api.js" {
  export * from "monaco-editor";
}
declare module "monaco-editor/editor/editor.worker.js?worker" {
  const WorkerCtor: new () => Worker;
  export default WorkerCtor;
}
declare module "monaco-editor/*";
