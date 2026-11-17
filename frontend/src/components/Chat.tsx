import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api } from "../api";
import { speak } from "../lib/speech";
import { ask, cancelAnswer } from "../lib/tutor";
import { handleVoiceText, useListening } from "../lib/useVoice";
import { currentLesson, useApp } from "../store";
import type { ChatMessage } from "../types";
import { Avatar } from "./Avatar";
import { IconMic, IconSend, IconStop, IconThumbDown, IconThumbUp, IconVolume } from "./Icons";

function codeText(children: React.ReactNode): string {
  if (typeof children === "string") return children;
  if (Array.isArray(children)) return children.map(codeText).join("");
  if (children && typeof children === "object" && "props" in children) return codeText((children as { props: { children: React.ReactNode } }).props.children);
  return "";
}

function Markdown({ text }: { text: string }) {
  const openModal = useApp((s) => s.openModal);
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          // every code block gets a one-click "Try it" into the playground
          pre: ({ children }) => (
            <pre>
              <button className="try-btn" onClick={() => openModal("compiler", { code: codeText(children).replace(/\n$/, "") })}>
                Try it
              </button>
              {children}
            </pre>
          ),
          a: ({ href, children }) => (
            <a href={href} target="_blank" rel="noreferrer" className="link">
              {children}
            </a>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}

function Message({ m }: { m: ChatMessage }) {
  const { setMessages, openLesson, toast } = useApp();
  const rate = async (rating: 1 | -1) => {
    if (!m.serverId) return;
    setMessages((ms) => ms.map((x) => (x.id === m.id ? { ...x, rating } : x)));
    await api.rate(m.serverId, rating).catch(() => toast("Couldn't save your feedback.", "bad"));
  };

  if (m.role === "user") {
    return (
      <div className="msg user">
        <div className="msg-body">{m.content}</div>
      </div>
    );
  }
  return (
    <div className={`msg ai${m.error ? " error" : ""}`}>
      <div className="msg-face" aria-hidden="true">
        <Avatar size={34} crop="face" />
      </div>
      <div className="msg-body">
        {m.content ? <Markdown text={m.content} /> : null}
        {m.streaming && <span className="caret" aria-label="Ms. Aanya is typing" />}
        {!!m.sources?.length && !m.streaming && !m.error && (
          <div className="sources" aria-label="Sources from the course">
            {m.sources.map((s) => (
              <button
                key={s.index}
                className="source-chip"
                title={s.snippet}
                onClick={() => s.lesson_id && openLesson(s.lesson_id)}
                disabled={!s.lesson_id}
              >
                [{s.index}] {s.title}
              </button>
            ))}
          </div>
        )}
        {!m.streaming && !m.error && m.serverId && (
          <div className="msg-tools">
            <button className="icon-btn" aria-label="Read aloud" onClick={() => speak(m.content)}>
              <IconVolume />
            </button>
            <button className="icon-btn" aria-label="Helpful" aria-pressed={m.rating === 1} onClick={() => rate(1)}>
              <IconThumbUp />
            </button>
            <button className="icon-btn" aria-label="Not helpful" aria-pressed={m.rating === -1} onClick={() => rate(-1)}>
              <IconThumbDown />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

export function Chat() {
  const { messages, user } = useApp();
  const lesson = useApp(currentLesson);
  const [text, setText] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  const streaming = messages.some((m) => m.streaming);
  const { listening, toggleOnce } = useListening();

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  const send = (e?: React.FormEvent) => {
    e?.preventDefault();
    const t = text.trim();
    if (!t || streaming) return;
    setText("");
    ask(t);
  };

  const suggestions = lesson
    ? [`Give me a real-life example of ${lesson.title.toLowerCase()}`, "What mistakes do beginners make here?", "Mujhe Hinglish mein samjhao"]
    : ["What is Python used for?", "How do I fix an IndentationError?", "Loop aur function mein kya difference hai?"];

  return (
    <div className="chat">
      <div className="chat-scroll" ref={scroller}>
        <div className="chat-inner" aria-live="polite">
          {messages.length === 0 && (
            <div className="chat-empty">
              <div className="avatar-circle"><Avatar size={120} crop="portrait" live /></div>
              <h2>Namaste{user?.name && user.name !== "Guest" ? `, ${user.name}` : ""}!</h2>
              <p>Ask me anything about Python, in English, Hindi or Hinglish. My answers point to the lesson they come from.</p>
              <div className="suggestions">
                {suggestions.map((s) => (
                  <button key={s} className="suggestion" onClick={() => ask(s)}>
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m) => (
            <Message key={m.id} m={m} />
          ))}
        </div>
      </div>
      <form className="composer" onSubmit={send}>
        <div className="composer-inner">
          <button
            type="button"
            className={`icon-btn${listening ? " listening" : ""}`}
            aria-label={listening ? "Stop listening" : "Ask by voice"}
            onClick={() => toggleOnce(handleVoiceText)}
          >
            <IconMic />
          </button>
          <label className="sr-only" htmlFor="ask">Ask Ms. Aanya</label>
          <textarea
            id="ask"
            rows={1}
            value={text}
            maxLength={2000}
            placeholder={lesson ? `Ask about ${lesson.title}…` : "Ask Ms. Aanya about Python…"}
            onChange={(e) => {
              setText(e.target.value);
              e.target.style.height = "auto";
              e.target.style.height = `${e.target.scrollHeight}px`;
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) send(e);
            }}
          />
          {streaming ? (
            <button type="button" className="send" aria-label="Stop answer" onClick={cancelAnswer}>
              <IconStop />
            </button>
          ) : (
            <button className="send" aria-label="Send" disabled={!text.trim()}>
              <IconSend />
            </button>
          )}
        </div>
        <p className="composer-hint">Enter to send, Shift + Enter for a new line. Voice: say "open loops" or "quiz me", or just ask.</p>
      </form>
    </div>
  );
}
