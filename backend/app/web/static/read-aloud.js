/* Local-only, explicitly started message reading; no account data or
 * audio files leave this module through Fenver networking/storage APIs. */
(function (root) {
"use strict";
const MAX_TEXT = 32000;
const CHUNK = 180;

function splitText(text) {
  if (typeof text !== "string" || !text.trim() || text.length > MAX_TEXT) return [];
  const chars = Array.from(text);
  const result = [];
  for (let offset = 0; offset < chars.length;) {
    let end = Math.min(chars.length, offset + CHUNK);
    if (end < chars.length) {
      for (let i = end - 1; i >= offset + Math.floor(CHUNK / 2); i--) {
        if (/[。！？；，、.!?;\s]/u.test(chars[i])) { end = i + 1; break; }
      }
    }
    const part = chars.slice(offset, end).join("");
    if (part.trim()) result.push(part);
    offset = end;
  }
  return result;
}

function preferredLanguage(text) {
  return /\p{Script=Han}/u.test(text) ? "zh" : "en";
}

function chooseLocalVoice(voices, language) {
  if (!Array.isArray(voices)) return null;
  const candidates = voices.filter(v => v?.localService === true &&
    typeof v.voiceURI === "string" && !!v.voiceURI && typeof v.name === "string" && !!v.name &&
    typeof v.lang === "string" && v.lang.toLowerCase().split(/[-_]/)[0] === language);
  return candidates.find(v => language === "zh" && v.lang.toLowerCase().replace("_","-") === "zh-cn") ||
    candidates.find(v => v.default === true) || candidates[0] || null;
}

function createReader(synth, Utterance, {setTimer = setTimeout, clearTimer = clearTimeout} = {}) {
  let active = null;
  const supported = () => !!synth && typeof Utterance === "function" &&
    typeof synth.getVoices === "function" && typeof synth.speak === "function" && typeof synth.cancel === "function";

  function finish(ticket, reason, cancel = false) {
    if (active !== ticket) return;
    active = null; // invalidate before cancellation; engines can call back synchronously
    if (ticket.timer !== null) clearTimer(ticket.timer);
    ticket.timer = null;
    if (cancel) { try { synth.cancel(); } catch (_) {} }
    try { ticket.notify(reason); } catch (_) {}
  }

  function stop() {
    if (active) finish(active, "stopped", true);
  }

  function start(key, text, current, notify = () => {}) {
    if (!supported() || !current()) return "unavailable";
    if (active?.key === key) { stop(); return "stopped"; }
    const chunks = splitText(text);
    if (!chunks.length) return "invalid";
    const language = preferredLanguage(text);
    let voice;
    try { voice = chooseLocalVoice(synth.getVoices(), language); }
    catch (_) { return "unavailable"; }
    if (!voice) { stop(); return "no_local_voice"; }
    stop();
    const ticket = {key, current, notify, chunks, index: 0, timer: null, utterance: null, voice};
    active = ticket;
    const next = () => {
      if (active !== ticket) return;
      if (!ticket.current()) { finish(ticket, "stopped", true); return; }
      if (ticket.index === ticket.chunks.length) { finish(ticket, "finished"); return; }
      try {
        // Re-check the exact local voice before each chunk. Never use an
        // unspecified/default engine, since that may select a remote voice.
        const fresh = synth.getVoices().find(v => v?.localService === true &&
          v.voiceURI === ticket.voice.voiceURI && v.lang === ticket.voice.lang && v.name === ticket.voice.name);
        if (!fresh) { finish(ticket, "no_local_voice", true); return; }
        const utterance = new Utterance(ticket.chunks[ticket.index++]);
        utterance.voice = fresh;
        utterance.lang = fresh.lang;
        ticket.utterance = utterance;
        const stillThis = () => active === ticket && ticket.utterance === utterance;
        utterance.onend = () => {
          if (!stillThis()) return;
          if (ticket.timer !== null) clearTimer(ticket.timer);
          ticket.timer = null; ticket.utterance = null;
          next();
        };
        utterance.onerror = () => { if (stillThis()) finish(ticket, "error", true); };
        ticket.timer = setTimer(() => { if (stillThis()) finish(ticket, "error", true); }, 45000);
        synth.speak(utterance);
      } catch (_) { finish(ticket, "error", true); }
    };
    next();
    return active === ticket ? "started" : "error";
  }

  return Object.freeze({supported, start, stop, active: key => active?.key === key});
}
const reader = createReader(root.speechSynthesis, root.SpeechSynthesisUtterance);
root.FenverReadAloud = reader;
if (typeof root.document?.addEventListener === "function")
  root.document.addEventListener("visibilitychange", () => {
    if (root.document.visibilityState === "hidden") reader.stop();
  });
if (typeof root.addEventListener === "function") root.addEventListener("pagehide", reader.stop);
if (typeof module !== "undefined" && module.exports)
  module.exports = {createReader, splitText, chooseLocalVoice, preferredLanguage};
})(globalThis);
