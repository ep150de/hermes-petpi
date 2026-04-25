# Changelog

All notable changes to hermes-petpi will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Initial project scaffold forked from pizero-openclaw
- Hermes Agent streaming client (OpenAI-compatible API)
- Pet sprite system with three themes: hermes-messenger, kiki-friend, mira-cat
- Configurable pet colors via PET_COLOR_PRIMARY / PET_COLOR_ACCENT
- Full TTS lip-sync (RMS-driven mouth shapes)
- Systemd service and deployment script

### Changed
- Replaced OpenClaw gateway with Hermes Agent backend
- Recolored default Kirby pet to gold/cyan (Hermes palette)
- Updated system prompts for Hermes persona

### Fixed
- N/A (initial release)

## [0.1.0] - 2026-04-24

Initial release — first working version on Raspberry Pi Zero + PiSugar WhisPlay.

### Features
- Push-to-talk voice recording via ALSA
- OpenAI Whisper transcription (gpt-4o-mini-transcribe)
- Streaming chat responses from Hermes Agent
- Real-time text rendering with word-wrap on 240×240 LCD
- Optional OpenAI TTS with pre-fetch pipeline
- Animated pet companion with idle/listening/thinking/talking/happy states
- Clock/date/battery/WiFi idle screen
- Auto-sleep display after configurable timeout
- Conversation history memory (configurable length)

### Hardware Support
- Raspberry Pi Zero 2 W / Pi Zero W
- PiSugar WhisPlay board (1.54" LCD, button, speaker, mic)
- PiSugar battery level detection (via Unix socket)

