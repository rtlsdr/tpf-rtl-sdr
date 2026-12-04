#!/usr/bin/env python3
"""Control de coordinación entre inicio manual y launcher GPIO."""
import socket
import sys
from pathlib import Path

SOCKET = Path(__file__).resolve().parents[1] / '.runtime' / 'launcher.sock'

if len(sys.argv) != 2 or sys.argv[1].upper() not in ('PAUSE', 'RESUME', 'STATUS'):
    sys.exit('Uso: python3 launcher_ctl.py PAUSE|RESUME|STATUS')

try:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(2)
        conn.connect(str(SOCKET))
        conn.sendall((sys.argv[1].upper() + '\n').encode())
        response = conn.recv(128).decode().strip()
except OSError as exc:
    print(f'[LAUNCHER] No disponible: {exc}', file=sys.stderr)
    sys.exit(2)

if response != 'OK' and sys.argv[1].upper() != 'STATUS':
    print(f'[LAUNCHER] {response}', file=sys.stderr)
    sys.exit(3)
if sys.argv[1].upper() == 'STATUS':
    print(response)
