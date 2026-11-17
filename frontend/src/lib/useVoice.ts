import { useEffect, useState } from "react";
import { useApp } from "../store";
import { speak } from "./speech";
import { ask } from "./tutor";
import { listeningMode, onListeningChange, parseCommand, startListening, stopListening } from "./voice";

/** What happens with a spoken sentence: navigate, quiz, or ask the tutor. */
export function handleVoiceText(text: string) {
  const app = useApp.getState();
  const cmd = parseCommand(text, app.lessons);
  switch (cmd.kind) {
    case "open": {
      const l = app.lessons.find((x) => x.id === cmd.lessonId)!;
      app.toast(`Opening ${l.title}`);
      app.openLesson(l.id);
      break;
    }
    case "quiz":
      app.set({ tutorOpen: true });
      window.dispatchEvent(new Event("pytutor:quiz"));
      break;
    case "next": {
      const i = app.lessons.findIndex((x) => x.id === app.lessonId);
      const nxt = app.lessons[i + 1];
      if (nxt) app.openLesson(nxt.id);
      break;
    }
    case "repeat":
      if (app.caption) speak(app.caption);
      break;
    default:
      ask(cmd.text);
  }
}

export function useListening() {
  const [listening, setListening] = useState(listeningMode() !== "off");
  const [always, setAlways] = useState(listeningMode() === "always");
  useEffect(
    () =>
      onListeningChange((on) => {
        setListening(on || listeningMode() === "always");
        setAlways(listeningMode() === "always");
      }),
    [],
  );
  return {
    listening,
    always,
    toggleOnce: (fn: (t: string) => void) => (listening ? stopListening() : startListening("once", fn)),
    toggleAlways: () => (always ? stopListening() : startListening("always", handleVoiceText)),
  };
}
