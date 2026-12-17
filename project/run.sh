#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python" ]]; then
    PYTHON="$VIRTUAL_ENV/bin/python"
elif [[ -x "$SCRIPT_DIR/../.venv/bin/python" ]]; then
    PYTHON="$SCRIPT_DIR/../.venv/bin/python"
elif [[ -x "$SCRIPT_DIR/.venv/bin/python" ]]; then
    PYTHON="$SCRIPT_DIR/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
else
    PYTHON="python"
fi

echo "==> Aplicando migrations..."
"$PYTHON" manage.py migrate --noinput

echo "==> Populando dados iniciais..."
"$PYTHON" manage.py popular_dados

if [[ "${1:-}" == "--setup-only" ]]; then
    echo "==> Banco preparado com sucesso."
    exit 0
fi

echo "==> Iniciando servidor Django..."
exec "$PYTHON" manage.py runserver "$@"
