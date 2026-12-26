import { useState, useRef, useEffect } from "react";

export function useVoice(setInput, panel) {
  const [locale, language] = useState(sessionStorage.speechLocale || "en-IN");
  const [listening, listen] = useState(false);
  const [speaking, speakingNow] = useState(false);
  const [auto, enable] = useState(sessionStorage.speakAnswers === "yes");
  const [notice, note] = useState("");
  const [micAction, setMicAction] = useState("");
  const active = useRef(null),
    utterance = useRef(null),
    autoRef = useRef(auto);

  const synth = window.speechSynthesis;
  function stopSpeech() {
    if (utterance.current) synth?.cancel();
    utterance.current = null;
    speakingNow(false);
  }
  function stop() {
    const rec = active.current;
    active.current = null;
    rec?.abort();
    setMicAction("");
    listen(false);
    stopSpeech();
  }
  useEffect(() => {
    if (panel !== "Ask Genie") {
      stop();
      note("");
    }
  }, [panel]);
  useEffect(
    () => () => {
      active.current?.abort();
      if (utterance.current) synth?.cancel();
    },
    [],
  );
  function toggle(value) {
    enable(value);
    autoRef.current = value;
    sessionStorage.speakAnswers = value ? "yes" : "no";
    if (!value) stopSpeech();
  }
  function speak(text, manual = false) {
    if (
      !manual &&
      (!autoRef.current || !document.querySelector("dialog[open] .composer"))
    )
      return;
    if (!synth || !window.SpeechSynthesisUtterance) {
      note("Read aloud is unavailable in this browser.");
      return;
    }
    stopSpeech();
    const clean = text
      .replace(/Order ID: *[\da-f-]+/gi, "")
      .replace(/[|*#_•]/g, " ")
      .replace(/₹(\d+)/g, "$1 rupees")
      .replace(/×/g, "times");
    const speech = new SpeechSynthesisUtterance(clean);
    speech.lang = locale;
    speech.rate = 0.97;
    const finish = () => {
      if (utterance.current === speech) {
        utterance.current = null;
        speakingNow(false);
      }
    };
    speech.onend = finish;
    speech.onerror = () => {
      if (utterance.current === speech) {
        note("Speech unavailable. Try another voice language.");
        finish();
      }
    };
    utterance.current = speech;
    speakingNow(true);
    synth.speak(speech);
  }
  async function record(previous) {
    if (active.current) return active.current.stop();
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
      return note(
        "Recording needs HTTPS or localhost and a compatible browser.",
      );
    stopSpeech();
    const controller = new AbortController(),
      chunks = [];
    let stream, recorder, timer, context, monitor;
    function stopMonitor() {
      clearInterval(monitor);
      context?.close().catch(() => {});
      context = null;
    }
    function release() {
      clearTimeout(timer);
      stopMonitor();
      stream?.getTracks().forEach((t) => t.stop());
    }
    const session = {
      abort() {
        controller.abort();
        release();
      },
      stop() {
        if (recorder?.state === "recording") {
          clearTimeout(timer);
          stopMonitor();
          recorder.stop();
        } else stop();
      },
    };
    active.current = session;
    listen(true);
    setMicAction("Cancel");
    note("Allow microphone access to record.");
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (controller.signal.aborted) return release();
      recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.onerror = () => {
        if (active.current === session) {
          stop();
          note("Recording failed. Try again.");
        }
      };
      recorder.onstop = async () => {
        release();
        if (controller.signal.aborted) return;
        setMicAction("Cancel");
        note("Transcribing with Groq…");
        try {
          const response = await fetch(
            "/api/voice/transcribe?language=" + locale.slice(0, 2),
            {
              method: "POST",
              signal: controller.signal,
              headers: { Authorization: "Bearer " + sessionStorage.token },
              body: new Blob(chunks, {
                type: recorder.mimeType || chunks[0]?.type,
              }),
            },
          );
          const data = await response.json();
          if (controller.signal.aborted) return;
          if (!response.ok)
            return note(
              typeof data.detail === "string"
                ? data.detail
                : "Check the voice server and retry.",
            );
          if (!data.text) return note("No speech detected. Try again.");
          setInput(
            [previous.trim(), data.text]
              .filter(Boolean)
              .join(" ")
              .slice(0, 2000),
          );
          note("Check the transcript, then tap Send.");
        } catch {
          if (!controller.signal.aborted)
            note("Cannot reach voice server. Retry or type.");
        } finally {
          if (active.current === session) stop();
        }
      };
      recorder.start();
      if (!sessionStorage.speakAnswers && synth) toggle(true);
      timer = setTimeout(() => session.stop(), 20000);
      setMicAction("Stop & transcribe");
      const manual = "Recording… Tap ■ to finish. Maximum 20 seconds.";
      note(manual);
      try {
        const Audio = window.AudioContext || window.webkitAudioContext;
        context = new Audio();
        const analyser = context.createAnalyser();
        analyser.fftSize = 2048;
        context.createMediaStreamSource(stream).connect(analyser);
        if (context.state === "suspended") await context.resume();
        if (!context || recorder.state !== "recording") return;
        const samples = new Float32Array(analyser.fftSize);
        let voiced = 0,
          lastSound = 0,
          floor = 0.003;
        note("Listening… Pause when done. Groq will transcribe automatically.");
        monitor = setInterval(() => {
          if (context?.state !== "running") {
            stopMonitor();
            note(manual);
            return;
          }
          analyser.getFloatTimeDomainData(samples);
          let energy = 0;
          for (const sample of samples) energy += sample * sample;
          const rms = Math.sqrt(energy / samples.length);
          const now = performance.now();
          // Ignore isolated clicks and adapt to low background noise.
          if (rms > Math.max(0.009, floor * 2.5)) {
            if (++voiced >= 3) lastSound = now;
          } else {
            floor = 0.95 * floor + 0.05 * rms;
            voiced = 0;
            if (lastSound && now - lastSound >= 1400) session.stop();
          }
        }, 40);
      } catch {
        stopMonitor();
      }
    } catch {
      release();
      if (active.current === session) {
        stop();
        note("Check microphone permissions and try again.");
      }
    }
  }
  return {
    locale,
    setLocale: (value) => {
      language(value);
      sessionStorage.speechLocale = value;
      note("");
    },
    micAction,
    record,
    listening,
    speaking,
    auto,
    notice,
    stop,
    speak,
    stopSpeech,
    toggle,
    clear: () => note(""),
  };
}
