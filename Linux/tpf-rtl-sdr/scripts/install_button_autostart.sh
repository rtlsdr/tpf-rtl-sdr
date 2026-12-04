#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
chmod +x "$ROOT/scripts/run_pi.sh" "$ROOT/scripts/start_button_launcher.sh"
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/rtl-sdr-joystick.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=RTL-SDR - Inicio por cruceta
Comment=Escuchar el boton central GPIO24 para ejecutar el analizador
Exec=$ROOT/scripts/start_button_launcher.sh
Terminal=false
X-GNOME-Autostart-enabled=true
EOF
printf 'Inicio por cruceta instalado en %s\n' "$HOME/.config/autostart/rtl-sdr-joystick.desktop"
printf 'Para activarlo, reinicie la sesion grafica o la Raspberry Pi.\n'
