# Quick Start Guide — hermes-petpi

## On your development machine (laptop/desktop)

1. **Clone and set up the repo**
```bash
git clone https://github.com/<your-org>/hermes-petpi.git
cd hermes-petpi
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. **Configure**
```bash
cp .env.example .env
nano .env   # fill in OPENAI_API_KEY and HERMES_BASE_URL
# For local testing, you can set DRY_RUN=true to skip API calls
```

3. **Run locally in dry-run mode** (no Pi required)
```bash
DRY_RUN=true PET_THEME=hermes-messenger python3 main.py
```
You'll see log messages instead of actual audio. Type your message when prompted.

4. **Test hardware** (once your Pi is set up)
```bash
python3 -c "from display import Display; d = Display(); d.set_idle_screen(); input('Press Enter to clear...'); d.clear(); d.cleanup()"
```
This should light up the LCD and show the idle clock.

## On your Raspberry Pi Zero

1. **Prepare the Pi**
   - Flash Raspberry Pi OS (32-bit Bookworm Lite) to SD card
   - Enable SSH and I²C (via `raspi-config`)
   - Update: `sudo apt update && sudo apt upgrade -y`

2. **Install PiSugar WhisPlay drivers**
   Follow the official guide:
   ```bash
   git clone https://github.com/PiSugar/whisplay-ai-chatbot.git
   # ... follow their setup instructions ...
   ```
   The driver must be installed at `/home/pi/Whisplay/Driver/`.

3. **Install hermes-petpi**
```bash
cd /home/pi
git clone https://github.com/<your-org>/hermes-petpi.git
cd hermes-petpi
python3 -m pip install --user -r requirements.txt
cp .env.example .env
nano .env   # set your keys
```

4. **Test once (manual start)**
```bash
python3 main.py
```
Press the button, speak, release. You should see transcription, streaming response, and hear TTS (if enabled).

5. **Install as systemd service**
```bash
# From your laptop (if you wrote a deploy script):
./sync.sh pi@pizero.local

# Or manually on the Pi:
sudo cp hermes-petpi.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable hermes-petpi
sudo systemctl start hermes-petpi
sudo systemctl status hermes-petpi
```

6. **Monitor**
```bash
# Real-time logs
sudo journalctl -u hermes-petpi -f

# Service status
sudo systemctl status hermes-petpi

# Restart
sudo systemctl restart hermes-petpi
```

## Connecting Hermes Agent

hermes-petpi expects an OpenAI-compatible chat completions endpoint:

```
POST /v1/chat/completions
{
  "model": "claude-3-opus-20240229",
  "stream": true,
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "Hello"}
  ]
}
```

If your Hermes Agent runs on a different host, set `HERMES_BASE_URL` accordingly. If CORS or auth is needed, adjust `hermes_client.py`.

## Troubleshooting Checklist

- [ ] SD card has at least 4 GB free
- [ ] PiSugar drivers at `/home/pi/Whisplay/Driver/WhisPlay.py`
- [ ] `arecord -l` lists the WhisPlay mic (card 1, device 0 typically)
- [ ] `aplay -l` lists the speaker output
- [ ] Network reachable: `curl $HERMES_BASE_URL/health` returns 200
- [ ] OpenAI API key valid (billing enabled)
- [ ] `python3 -c "import PIL; print(PIL.__version__"` works
- [ ] Service is enabled: `sudo systemctl is-enabled hermes-petpi` → "enabled"

## Next Steps

- Tune `PET_THEME` and colors to your liking
- Adjust `OPENAI_TTS_INSTRUCTIONS` for voice personality
- Reduce `CONVERSATION_HISTORY_LENGTH` if responses drift
- Lower `UI_MAX_FPS` to save battery (2–3 FPS is fine for text)
