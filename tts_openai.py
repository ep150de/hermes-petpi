"""OpenAI TTS playback with pre-fetching for gapless sentence transitions."""

import math
import queue
import struct
import subprocess
import threading
import time

import requests

import config

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:
    _HAS_NUMPY = False

_SENTINEL = object()
_MOUTH_WINDOW_MS = 80


class TTSPlayer:
    """Two-thread pipeline: fetcher downloads WAV ahead, player plays without gaps."""

    def __init__(self):
        self._submit_q: queue.Queue[str | object] = queue.Queue()
        self._play_q: queue.Queue[tuple[str, bytes] | object] = queue.Queue(maxsize=2)
        self._cancel = threading.Event()
        self._done = threading.Event()

        self._full_text = ""
        self._mouth_timeline: list[int] = []
        self._playback_start: float = 0.0
        self._playback_duration: float = 0.0
        self.is_speaking = threading.Event()
        self._aplay_proc: subprocess.Popen | None = None

        self._volume_set = False

        self._fetcher = threading.Thread(target=self._fetch_loop, daemon=True)
        self._player = threading.Thread(target=self._play_loop, daemon=True)
        self._fetcher.start()
        self._player.start()

    @property
    def current_text(self) -> str:
        """Return a short trailing fragment matching what the voice is saying right now."""
        if not self.is_speaking.is_set() or self._playback_duration <= 0:
            return ""
        text = self._full_text
        if not text:
            return ""
        words = text.split()
        if not words:
            return ""
        elapsed = time.monotonic() - self._playback_start - 0.25
        if elapsed < 0:
            return ""
        progress = min(1.0, elapsed / self._playback_duration)
        word_idx = min(int(progress * len(words)), len(words) - 1)
        end = word_idx + 1
        start = max(0, end - 4)
        return " ".join(words[start:end])

    def get_mouth_shape(self) -> int:
        """Return mouth shape 0–3 based on current audio RMS timeline, -1 if not playing."""
        if not self.is_speaking.is_set() or not self._mouth_timeline:
            return -1
        elapsed = time.monotonic() - self._playback_start
        frame_idx = int(elapsed * 1000 / _MOUTH_WINDOW_MS)
        if 0 <= frame_idx < len(self._mouth_timeline):
            return self._mouth_timeline[frame_idx]
        return -1

    def submit(self, text: str) -> None:
        t = (text or "").strip()
        if not t or config.DRY_RUN:
            return
        self._submit_q.put(t)

    def flush(self) -> None:
        """Block until all queued sentences have been played."""
        self._done.clear()
        self._submit_q.put(_SENTINEL)
        self._done.wait(timeout=120)

    def cancel(self) -> None:
        self._cancel.set()
        if self._aplay_proc:
            try:
                self._aplay_proc.kill()
            except Exception:
                pass
        self._submit_q.put(_SENTINEL)
        try:
            # Drain any remaining audio
            while True:
                self._play_q.get_nowait()
        except queue.Empty:
            pass

    # ── Fetcher thread ──────────────────────────────────────────────────────────

    def _fetch_loop(self):
        while not self._cancel.is_set():
            text = self._submit_q.get()
            if text is _SENTINEL:
                self._submit_q.put(_SENTINEL)
                break
            self._fetch_and_enqueue(text)

    def _fetch_and_enqueue(self, text: str):
        if config.DRY_RUN or not config.OPENAI_API_KEY:
            return

        url = "https://api.openai.com/v1/audio/speech"
        headers = {"Authorization": f"Bearer {config.OPENAI_API_KEY}"}
        body = {
            "model": config.OPENAI_TTS_MODEL,
            "input": text,
            "voice": config.OPENAI_TTS_VOICE,
            "response_format": "wav",
            "instructions": config.OPENAI_TTS_INSTRUCTIONS,
        }

        try:
            resp = requests.post(url, json=body, headers=headers, timeout=30)
            if resp.status_code != 200:
                print(f"[tts] fetch failed ({resp.status_code}): {resp.text[:200]}")
                self._submit_q.put(_SENTINEL)
                return
            wav_bytes = resp.content
            # Compute mouth timeline from PCM RMS (noise-gate + 4-level quantizer)
            timeline = self._compute_mouth_timeline(wav_bytes)
            self._play_q.put((text, wav_bytes, timeline))
        except Exception as e:
            print(f"[tts] fetch error: {e}")
            self._submit_q.put(_SENTINEL)

    def _compute_mouth_timeline(self, wav_bytes: bytes, window_ms: int = _MOUTH_WINDOW_MS) -> list[int]:
        try:
            import wave
            import io
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                n_frames = wf.getnframes()
                raw = wav_bytes[44:44 + n_frames * 2]  # skip WAV header (44 bytes)
                n_samples = n_frames
                samples = struct.unpack(f"<{n_samples}h", raw[: n_samples * 2])
        except Exception:
            # Fallback: flat timeline
            duration = 2.0
            n_frames = int(duration * 1000 / window_ms)
            return [0] * n_frames

        rate = 24000  # OpenAI TTS sample rate
        samples_per_window = int(rate * window_ms / 1000)
        n_windows = max(1, len(samples) // samples_per_window)
        timeline: list[int] = []

        for i in range(n_windows):
            start = i * samples_per_window
            end = min(start + samples_per_window, len(samples))
            window = samples[start:end]
            rms = math.sqrt(sum(s * s for s in window) / len(window)) if window else 0.0
            # 4-level mouth shape by RMS (tuned for 16-bit)
            if rms < 800:
                shape = 0
            elif rms < 2000:
                shape = 1
            elif rms < 6000:
                shape = 2
            else:
                shape = 3
            timeline.append(shape)

        return timeline

    # ── Player thread ────────────────────────────────────────────────────────────

    def _play_loop(self):
        while not self._cancel.is_set():
            item = self._play_q.get()
            if item is _SENTINEL:
                self._play_q.put(_SENTINEL)
                break

            text, wav_bytes, timeline = item
            self._full_text = text
            self._mouth_timeline = timeline

            # Play via aplay (ALSA) — PiZero 1-core is fine for mono 24kHz
            try:
                import tempfile, os as _os
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                    f.write(wav_bytes)
                    wav_path = f.name
                # Gain boost via amixer (optional)
                if config.OPENAI_TTS_GAIN_DB and not self._volume_set:
                    try:
                        subprocess.run(
                            ["amixer", "-c", str(config.AUDIO_OUTPUT_CARD), "set", "PCM", f"{config.OPENAI_TTS_GAIN_DB}dB"],
                            capture_output=True, timeout=2,
                        )
                        self._volume_set = True
                    except Exception:
                        pass
                self._aplay_proc = subprocess.Popen(
                    ["aplay", "-D", config.AUDIO_OUTPUT_DEVICE, "-r", "24000", "-f", "S16_LE", "-c", "1", wav_path],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self._playback_start = time.monotonic()
                self._playback_duration = len(timeline) * (_MOUTH_WINDOW_MS / 1000.0)
                self.is_speaking.set()
                self._aplay_proc.wait()
                self.is_speaking.clear()
                _os.unlink(wav_path)
                self._playback_duration = 0.0
            except Exception as e:
                print(f"[tts] playback error: {e}")
                self.is_speaking.clear()

        self._done.set()
