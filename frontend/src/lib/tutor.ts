// Sends a question to Ms. Aanya and streams the answer into the chat.
import { streamChat } from "../api";
import { useApp } from "../store";
import { speak } from "./speech";

let controller: AbortController | null = null;
const uid = () => Math.random().toString(36).slice(2);

export type AskMode = "chat" | "explain_simple" | "example";

export async function ask(text: string, mode: AskMode = "chat") {
  const app = useApp.getState();
  controller?.abort();
  controller = new AbortController();

  const history = app.messages
    .filter((m) => !m.error && !m.streaming && m.content)
    .slice(-16)
    .map(({ role, content }) => ({ role, content }));

  const replyId = uid();
  app.setMessages((ms) => [
    ...ms,
    { id: uid(), role: "user", content: text },
    { id: replyId, role: "assistant", content: "", streaming: true },
  ]);
  app.set({ view: "chat" });

  const patch = (p: Partial<(typeof app.messages)[number]>) =>
    useApp.getState().setMessages((ms) => ms.map((m) => (m.id === replyId ? { ...m, ...p } : m)));
  let answer = "";

  await streamChat(
    { message: text, lesson_id: app.lessonId, mode, history },
    {
      onSources: (sources) => patch({ sources }),
      onToken: (t) => {
        answer += t;
        patch({ content: answer });
      },
      onDone: (serverId) => {
        patch({ streaming: false, serverId });
        speak(answer);
      },
      onError: (message) => patch({ streaming: false, error: true, content: message }),
    },
    controller.signal,
  );
}

export function cancelAnswer() {
  controller?.abort();
  useApp.getState().setMessages((ms) => ms.map((m) => (m.streaming ? { ...m, streaming: false } : m)));
}
