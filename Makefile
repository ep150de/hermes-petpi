.PHONY: help install test deploy clean lint

help:
	@echo "hermes-petpi — Makefile shortcuts"
	@echo ""
	@echo "  make install      Install Python dependencies (in venv or system)"
	@echo "  make test         Run quick sanity checks"
	@echo "  make dry-run      Launch in DRY_RUN mode (no API calls)"
	@echo "  make deploy       Deploy to Pi (requires PI_HOST env var)"
	@echo "  make clean        Remove .pyc, __pycache__, .env (careful)"
	@echo "  make lint         Run pyright type checker"
	@echo ""
	@echo "Example:"
	@echo "  PI_HOST=pi@pizero.local make deploy"

install:
	python3 -m pip install --upgrade pip
	python3 -m pip install -r requirements.txt
	@echo "✅ Dependencies installed"

test:
	@echo "=== Syntax check ==="
	python3 -m py_compile main.py display.py config.py hermes_client.py transcribe_openai.py tts_openai.py record_audio.py button_ptt.py
	@echo "✅ All files compile"
	@echo ""
	@echo "=== Import test ==="
	cd /tmp && python3 -c "import sys; sys.path.insert(0, '$(PWD)'; import config; print(f'Config loaded: PET_THEME={config.PET_THEME}')"
	@echo "✅ Imports work"

dry-run:
	DRY_RUN=true PET_THEME=hermes-messenger python3 main.py

deploy:
	@if [ -z "$(PI_HOST)" ]; then echo "Error: set PI_HOST (e.g. PI_HOST=pi@pizero.local)"; exit 1; fi
	./sync.sh $(PI_HOST)

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf .venv/ venv/ build/ dist/ *.egg-info 2>/dev/null || true
	@echo "✅ Cleaned (kept .env)"

lint:
	pyright
	@echo "✅ Type check passed"
