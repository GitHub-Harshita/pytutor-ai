import { useEffect, useState } from "react";
import { api, type TTSStatus } from "../api";
import { speak } from "../lib/speech";
import { useApp, useSettings, type Theme } from "../store";

const PREVIEW = "Hi! I'm Ms. Aanya. Chaliye, aaj hum Python mein loops seekhte hain. It's going to be fun!";
import { Modal } from "./Modal";

export function SettingsModal() {
  const s = useSettings();
  const openModal = useApp((a) => a.openModal);
  const [voices, setVoices] = useState<TTSStatus | null>(null);
  useEffect(() => {
    api.ttsStatus().then(setVoices).catch(() => setVoices(null));
  }, []);
  const natural = s.voiceEngine === "natural";
  const naturalReady = !!voices?.available;

  return (
    <Modal title="Settings" narrow onClose={() => openModal(null)}>
      <div className="setting">
        <div>
          <b>Theme</b>
          <span>System follows your device</span>
        </div>
        <div className="seg" role="group" aria-label="Theme">
          {(["system", "light", "dark"] as Theme[]).map((t) => (
            <button key={t} aria-pressed={s.theme === t} onClick={() => s.update({ theme: t })}>
              {t[0].toUpperCase() + t.slice(1)}
            </button>
          ))}
        </div>
      </div>
      <div className="setting">
        <div>
          <b>Read lessons aloud</b>
          <span>Ms. Aanya speaks explanations and answers</span>
        </div>
        <button className="switch" role="switch" aria-checked={s.tts} aria-label="Read lessons aloud" onClick={() => s.update({ tts: !s.tts })} />
      </div>
      <div className="setting">
        <div>
          <b>Voice</b>
          <span>
            {!natural
              ? "Your browser's built-in voice"
              : voices && !naturalReady
                ? "Natural voice needs GEMINI_API_KEY on the server, so the browser voice is used for now"
                : "Natural AI voice (sounds like a real person)"}
          </span>
        </div>
        <div className="seg" role="group" aria-label="Voice">
          <button aria-pressed={natural} onClick={() => s.update({ voiceEngine: "natural" })}>
            Natural
          </button>
          <button aria-pressed={!natural} onClick={() => s.update({ voiceEngine: "browser" })}>
            Browser
          </button>
        </div>
      </div>
      {natural && naturalReady && (
        <div className="setting">
          <div>
            <b>Her voice</b>
            <span>Pick the one that feels most like Ms. Aanya</span>
          </div>
          <div className="voice-pick">
            <select
              aria-label="Ms. Aanya's voice"
              value={s.voiceName || voices!.default_voice}
              onChange={(e) => s.update({ voiceName: e.target.value })}
            >
              {voices!.voices.map((v) => (
                <option key={v.name} value={v.name}>
                  {v.name} · {v.character}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}
      <div className="setting">
        <div>
          <b>Hear a sample</b>
          <span>Check the voice, speed and volume</span>
        </div>
        <button className="btn btn-quiet btn-sm" onClick={() => speak(PREVIEW)}>
          ▶ Preview
        </button>
      </div>
      <div className="setting">
        <div>
          <b>Voice speed</b>
          <span>{s.rate.toFixed(2)}×</span>
        </div>
        <input
          type="range" min={0.7} max={1.3} step={0.05} value={s.rate} aria-label="Voice speed"
          onChange={(e) => s.update({ rate: Number(e.target.value) })}
          onMouseUp={() => speak("This is how fast I will speak.")}
        />
      </div>
      <div className="setting">
        <div>
          <b>Volume</b>
          <span>{Math.round(s.volume * 100)}%</span>
        </div>
        <input type="range" min={0} max={1} step={0.05} value={s.volume} aria-label="Volume" onChange={(e) => s.update({ volume: Number(e.target.value) })} />
      </div>
      <div className="setting">
        <div>
          <b>Welcome intro</b>
          <span>Watch Ms. Aanya's greeting again</span>
        </div>
        <button className="btn btn-quiet btn-sm" onClick={() => useApp.getState().set({ modal: null, introOpen: true })}>
          Replay
        </button>
      </div>
      <div className="setting">
        <div>
          <b>Text size</b>
          <span>{Math.round(s.fontScale * 100)}%</span>
        </div>
        <input type="range" min={0.85} max={1.25} step={0.05} value={s.fontScale} aria-label="Text size" onChange={(e) => s.update({ fontScale: Number(e.target.value) })} />
      </div>
    </Modal>
  );
}
