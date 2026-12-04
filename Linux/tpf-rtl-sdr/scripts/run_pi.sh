#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Evitar dos instancias usando el mismo dongle RTL-SDR.
mkdir -p .runtime
exec 9>.runtime/analyzer.lock
if ! flock -n 9; then
  echo '[RTL-SDR] El analizador ya se está ejecutando.' >&2
  exit 2
fi

# Si se inició desde la terminal, pausar el detector antes de usar GPIO24.
# Si el detector no existe, ignorar un socket viejo y continuar.
# Si existe pero no responde, NO abrir la V7 para evitar conflicto GPIO.
RESUME_LAUNCHER=0
if [[ "${RTL_FROM_BUTTON:-0}" != 1 ]]; then
  if [[ -S .runtime/launcher.sock ]]; then
    if launcher_result=$(python3 scripts/launcher_ctl.py PAUSE 2>&1); then
      RESUME_LAUNCHER=1
    elif pgrep -u "$(id -u)" -f '[l]auncher_gpio[.]py' >/dev/null; then
      echo "[RTL-SDR] El detector GPIO sigue activo, pero no responde: $launcher_result" >&2
      echo '[RTL-SDR] No se inicia otra instancia para evitar conflictos.' >&2
      exit 3
    else
      echo '[LAUNCHER] Socket antiguo sin detector activo. Continuando en modo manual.'
      rm -f .runtime/launcher.sock
    fi
  elif pgrep -u "$(id -u)" -f '[l]auncher_gpio[.]py' >/dev/null; then
    echo '[RTL-SDR] Detector GPIO activo pero sin socket. No se inicia para evitar conflictos.' >&2
    exit 3
  fi
fi

cleanup() {
  if [[ "$RESUME_LAUNCHER" == 1 ]]; then
    python3 scripts/launcher_ctl.py RESUME || true
  fi
}
trap cleanup EXIT

if [[ -x .venv/bin/python ]]; then
  .venv/bin/python app/main.py
else
  python3 app/main.py
fi
