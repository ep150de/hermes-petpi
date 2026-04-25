# hermes-petpi — Hermes Agent Companion for Raspberry Pi Zero

A voice-controlled AI companion device built on Raspberry Pi Zero W with PiSugar WhisPlay board. Similar to [pizero-openclaw](https://github.com/sebastianvkl/pizero-openclaw), but powered by **Hermes Agent** instead of OpenClaw gateway.

## Project Overview

Press a button, speak, and get a streamed AI response on a 1.54" LCD — powered by Hermes Agent's Claude-based intelligence, OpenAI Whisper for transcription, and OpenAI TTS for speech output.

**The Pet UI:** A cute animated sprite (inspired by Kirby-style) that lives on your Pi's screen, expressing different emotional states as Hermes thinks and responds.

## Architecture

```
Button press → Record audio → Transcribe (OpenAI Whisper) → Stream LLM response (Hermes Agent)
                                                                              → Display text + pet animation
                                                                              → Speak aloud (TTS, optional)
```

### Key Components

| Module | Purpose | Notes |
|--------|---------|-------|
| `main.py` | Orchestrator — state machine, threading, lifecycle | Similar to openclaw pattern |
| `display.py` | LCD rendering — sprite animations, text streaming, idle clock | Extends openclaw display with Hermes branding |
| `hermes_client.py` | Streaming HTTP client for Hermes Agent API | Replaces `openclaw_client.py` |
| `transcribe_openai.py` | Speech-to-text via OpenAI Whisper API | Could be swapped for local model |
| `tts_openai.py` | Text-to-speech with pre-fetch pipeline | Mouth sync for pet sprite |
| `record_audio.py` | ALSA audio recording via arecord | Same as openclaw |
| `button_ptt.py` | Push-to-talk button state machine | No changes needed |
| `config.py` | Configuration from .env file | New Hermes-specific options |
| `hermes-petpi.service` | Systemd service unit | Auto-start on boot |

### Hardware Requirements

- **Raspberry Pi Zero 2 W** (or Pi Zero W)
- **[PiSugar WhisPlay board](https://www.pisugar.com)** — 1.54" LCD (240×240), push-to-talk button, speaker, microphone
- **PiSugar battery** (optional) — charge level shown on screen

### Software Requirements

- Raspberry Pi OS (Bookworm or later, 32-bit)
- Python 3.11+
- OpenAI API key — for Whisper transcription and TTS
- Hermes Agent instance — running with WebSocket/HTTP streaming API enabled

## State Machine

The pet UI expresses different states through animated sprites:

```
IDLE          → Gentle breathing bob, smiling
  ↓ (button press)
LISTENING     → Big eyes, small mouth, attentive stance
  ↓ (button release, valid audio)
TRANSCRIBING  → Thinking eyes (darts up/down), closed mouth
  ↓ (transcription done)
THINKING      → Thinking eyes, spinner or focused expression
  ↓ (first token arrives)
STREAMING/TALKING → Mouth moves in sync with TTS (if enabled)
  ↓ (response complete)
DONE          → Happy closed eyes, smile — holds for 30s then returns to IDLE
  ↓ (timeout or button press)
IDLE          → Clock/date/battery/WiFi screen
```

## Pet Sprite System

Building on openclaw's pixel-art Kirby clone, we offer multiple pet themes:

1. **hermes-messenger** (default) — Winged messenger sprite with Hermes colors
2. **kiki-the-friend** — Cutie frog-like friend (from openclaw, slightly modified)
3. **mira-the-cat** — Tabby cat style
4. **custom** — User can provide their own 30×30 pixel sprite sheet

Each pet has animated states: idle, listening, thinking, talking (mouth shapes 0–3), blink, happy.

**Configuration:**
```
PET_THEME=hermes-messenger
PET_COLOR_PRIMARY=(200, 130, 50)   # gold/amber
PET_COLOR_ACCENT=(0, 150, 255)     # cyan
```

## Integration with Hermes Agent

Hermes Agent exposes a streaming chat endpoint compatible with OpenAI's chat completions API format.

**Expected API:**
```
POST /v1/chat/completions
{
  "model": "hermes-claude-3-opus",
  "stream": true,
  "messages": [...],
  "system": "You are a friendly voice assistant on a tiny screen..."
}
```

Returns Server-Sent Events (SSE) with `choices[0].delta.content` chunks.

**Alternative:** If your Hermes instance uses a custom API, you can implement a custom adapter in `hermes_client.py`.

## Configuration (.env)

```bash
# OpenAI credentials (for Whisper + TTS)
OPENAI_API_KEY="sk-..."

# Hermes Agent connection
HERMES_BASE_URL="http://localhost:8000"
HERMES_API_TOKEN="your-token-here"   # if auth is enabled
HERMES_MODEL="claude-3-opus-20240229"  # model identifier
HERMES_SYSTEM_PROMPT="You are Hermes, a friendly voice assistant..."

# Audio
AUDIO_DEVICE="plughw:1,0"
AUDIO_SAMPLE_RATE=16000

# TTS
ENABLE_TTS="true"
OPENAI_TTS_VOICE="alloy"
OPENAI_TTS_SPEED=1.1

# Display
LCD_BACKLIGHT=70
UI_MAX_FPS=4
PET_THEME="hermes-messenger"

# Behavior
CONVERSATION_HISTORY_LENGTH=5
RESPONSE_HOLD_TIMEOUT=30
SLEEP_TIMEOUT=60
```

## Installation

1. **Flash Raspberry Pi OS** (32-bit, Bookworm Lite recommended)
2. **Install PiSugar drivers** — Follow the [PiSugar WhisPlay setup guide](https://github.com/PiSugar/whisplay-ai-chatbot)
3. **Clone and set up hermes-petpi:**

```bash
git clone https://github.com/<your-org>/hermes-petpi.git
cd hermes-petpi
cp .env.example .env
# Edit .env with your OpenAI key and Hermes Agent URL
pip3 install -r requirements.txt
```

4. **Deploy to Pi:**

```bash
./sync.sh pi@pizero.local   # or your Pi's hostname/IP
```

5. **Enable systemd service:**

```bash
ssh pi@pizero.local "sudo systemctl enable hermes-petpi"
sudo systemctl start hermes-petpi
```

## Development Roadmap

- [ ] Phase 1 — Fork openclaw, replace OpenClaw API with Hermes chat endpoint
- [ ] Phase 2 — Design and implement Hermes-themed pet sprites (winged messenger)
- [ ] Phase 3 — Add system status indicators (Hermes Agent connectivity, LLM availability)
- [ ] Phase 4 — Support local Whisper (via `whisper.cpp`) for offline transcription
- [ ] Phase 5 — Add gesture support (shake → dismiss, double-tap → toggle mute)
- [ ] Phase 6 — Multiple pet themes and user-customizable sprites

## Differences from pizero-openclaw

| Feature | pizero-openclaw | hermes-petpi |
|---------|----------------|--------------|
| LLM Backend | OpenClaw gateway (custom) | **Hermes Agent** (Claude) |
| Pet Theme | Kirby-style blob | **Hermes messenger** (winged) + multiple options |
| System Status | Basic clock/battery | + Hermes connection status indicator |
| API | OpenClaw SSE | **OpenAI-compatible SSE** (easier Hermes integration) |
| Extensibility | Closed gateway | Open client — plug in any OpenAI-compatible API |

## License

MIT
