"""Configuration management for hermes-petpi.

All settings loaded from environment variables (via .env file).
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── Hermes Agent / LLM ────────────────────────────────────────────────────────

HERMES_BASE_URL = os.environ.get(
    "HERMES_BASE_URL", "http://localhost:8000"
)
HERMES_API_TOKEN = os.environ.get("HERMES_API_TOKEN", "")
HERMES_MODEL = os.environ.get("HERMES_MODEL", "claude-3-opus-20240229")
HERMES_SYSTEM_PROMPT = os.environ.get(
    "HERMES_SYSTEM_PROMPT",
    "You are Hermes, a friendly and concise voice assistant on a tiny 1.54-inch screen. "
    "Keep responses brief (2-3 short sentences) so they fit on the small display. "
    "Be warm, helpful, and use simple language. When asked about yourself, say you're "
    "a messenger AI companion built to help on the go.",
)

# Conversation memory
CONVERSATION_HISTORY_LENGTH = int(
    os.environ.get("CONVERSATION_HISTORY_LENGTH", "5")
)

# Streaming timeout (seconds) — how long we wait for first token before showing spinner
STREAM_FIRST_TOKEN_TIMEOUT = int(os.environ.get("STREAM_FIRST_TOKEN_TIMEOUT", "30"))

# ── OpenAI credentials (Whisper + TTS) ────────────────────────────────────────

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")

# Transcription
OPENAI_TRANSCRIBE_MODEL = os.environ.get(
    "OPENAI_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe"
)

# Text-to-speech
ENABLE_TTS = os.environ.get("ENABLE_TTS", "true").lower() in ("true", "1", "yes")
OPENAI_TTS_MODEL = os.environ.get("OPENAI_TTS_MODEL", "tts-1")
OPENAI_TTS_VOICE = os.environ.get("OPENAI_TTS_VOICE", "alloy")
OPENAI_TTS_SPEED = float(os.environ.get("OPENAI_TTS_SPEED", "1.1"))       # 0.25–4.0
OPENAI_TTS_GAIN_DB = float(os.environ.get("OPENAI_TTS_GAIN_DB", "9"))     # software volume boost
OPENAI_TTS_INSTRUCTIONS = os.environ.get(
    "OPENAI_TTS_INSTRUCTIONS",
    "Speak in a warm, sweet, and playful tone with a gentle high pitch. "
    "Sound like an adorable, tiny friend who is genuinely excited to help. "
    "Use natural breathing and smooth pacing — never robotic or monotone. "
    "Let sentences flow into each other without awkward pauses.",
)

# ── Audio ────────────────────────────────────────────────────────────────────

AUDIO_DEVICE = os.environ.get("AUDIO_DEVICE", "plughw:1,0")
AUDIO_OUTPUT_DEVICE = os.environ.get("AUDIO_OUTPUT_DEVICE", "default")
AUDIO_SAMPLE_RATE = int(os.environ.get("AUDIO_SAMPLE_RATE", "16000"))

# Silence gate: RMS below this is considered empty (16-bit range 0–32768)
SILENCE_RMS_THRESHOLD = float(os.environ.get("SILENCE_RMS_THRESHOLD", "200"))

# Dry-run bypasses API calls (useful for UI testing without credits)
DRY_RUN = not OPENAI_API_KEY or os.environ.get("DRY_RUN", "false").lower() in ("true", "1")

# ── Display / UI ─────────────────────────────────────────────────────────────

LCD_BACKLIGHT = int(os.environ.get("LCD_BACKLIGHT", "70"))        # 0–100 brightness
UI_MAX_FPS = int(os.environ.get("UI_MAX_FPS", "4"))              # cap display refreshes
RESPONSE_HOLD_TIMEOUT = int(os.environ.get("RESPONSE_HOLD_TIMEOUT", "30"))  # secs before idle
SLEEP_TIMEOUT = int(os.environ.get("SLEEP_TIMEOUT", "60"))       # secs of inactivity

# Pet theme selection
PET_THEME = os.environ.get("PET_THEME", "hermes-messenger").lower()
PET_COLOR_PRIMARY = tuple(
    int(x.strip())
    for x in os.environ.get("PET_COLOR_PRIMARY", "200,130,50").split(",")
)
PET_COLOR_ACCENT = tuple(
    int(x.strip())
    for x in os.environ.get("PET_COLOR_ACCENT", "0,150,255").split(",")
)

# ── Hermes Client ─────────────────────────────────────────────────────────────

# Connection retry settings
HERMES_REQUEST_TIMEOUT = int(os.environ.get("HERMES_REQUEST_TIMEOUT", "30"))  # connect/read timeout
HERMES_MAX_RETRIES = int(os.environ.get("HERMES_MAX_RETRIES", "3"))

# ── Logging ──────────────────────────────────────────────────────────────────

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
LOG_FILE = os.environ.get("LOG_FILE", "/tmp/hermes-petpi.log")


def print_config() -> None:
    """Print non-secret configuration for debugging."""
    print(f"HERMES_BASE_URL         = {HERMES_BASE_URL}")
    print(f"HERMES_MODEL            = {HERMES_MODEL}")
    print(f"HERMES_SYSTEM_PROMPT    = {HERMES_SYSTEM_PROMPT[:60]}...")
    print(f"OPENAI_TRANSCRIBE_MODEL = {OPENAI_TRANSCRIBE_MODEL}")
    print(f"OPENAI_TTS_MODEL        = {OPENAI_TTS_MODEL}")
    print(f"OPENAI_TTS_VOICE        = {OPENAI_TTS_VOICE}")
    print(f"OPENAI_TTS_SPEED        = {OPENAI_TTS_SPEED}")
    print(f"OPENAI_TTS_GAIN_DB      = {OPENAI_TTS_GAIN_DB}")
    print(f"ENABLE_TTS              = {ENABLE_TTS}")
    print(f"AUDIO_DEVICE            = {AUDIO_DEVICE}")
    print(f"AUDIO_SAMPLE_RATE       = {AUDIO_SAMPLE_RATE}")
    print(f"LCD_BACKLIGHT           = {LCD_BACKLIGHT}")
    print(f"PET_THEME               = {PET_THEME}")
    print(f"OPENAI_API_KEY set      = {bool(OPENAI_API_KEY)}")
    print(f"HERMES_API_TOKEN set    = {bool(HERMES_API_TOKEN)}")
    print(f"DRY_RUN                 = {DRY_RUN}")
