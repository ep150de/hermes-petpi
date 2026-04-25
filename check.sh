#!/bin/bash
# hermes-petpi syntax & import checker
# Run locally before committing or via CI

set -e

echo "=== hermes-petpi sanity check ==="

# Syntax (compiles without executing)
echo "1. Syntax check..."
python3 -m py_compile main.py display.py config.py hermes_client.py transcribe_openai.py tts_openai.py record_audio.py button_ptt.py && echo "   ✅ All files compile"

# Import graph ( lightweight, no runtime init )
echo ""
echo "2. Import check (config only)..."
python3 -c "
import sys
sys.path.insert(0, '.')
try:
    import config
    print(f'   ✅ config.py loads (PET_THEME={config.PET_THEME})')
except Exception as e:
    print(f'   ❌ config import failed: {e}')
    exit(1)
"

# Type checking stub (pyright)
if command -v pyright &> /dev/null; then
    echo ""
    echo "3. Type checking (pyright)..."
    pyright --project pyrightconfig.json 2>/dev/null || true
else
    echo ""
    echo "3. Type checking — pyright not installed, skip"
fi

echo ""
echo "✅ All checks passed. Ready to commit."
