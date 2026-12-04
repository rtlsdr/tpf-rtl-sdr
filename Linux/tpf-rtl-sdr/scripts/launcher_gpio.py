#!/usr/bin/env python3
"""Supervisor del arranque por pulsador, compatible con inicio manual.

Este proceso NUNCA reserva GPIO. Un proceso hijo button_waiter.py
mantiene GPIO24 solo mientras espera una pulsacion y TERMINA antes de
que arranque main.py; así el sistema operativo libera el pin de forma
inequívoca. La terminal puede pedir PAUSE/RESUME mediante socket UNIX.
"""
from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / '.runtime'
SOCKET = RUNTIME / 'launcher.sock'
WAIT_SCRIPT = ROOT / 'scripts' / 'button_waiter.py'
RUN_SCRIPT = ROOT / 'scripts' / 'run_pi.sh'


class Launcher:
    def __init__(self):
        self.lock = threading.RLock()
        self.state = 'starting'
        self.waiter: subprocess.Popen | None = None
        self.server: socket.socket | None = None

    def _spawn_waiter(self):
        # Llamar con lock tomado y nunca si existe un proceso previo.
        if self.waiter is not None:
            return
        self.waiter = subprocess.Popen([
            '/usr/bin/python3', '-u', str(WAIT_SCRIPT)
        ], cwd=str(ROOT))
        self.state = 'waiting'
        print('[LAUNCHER] Escuchando GPIO24 en un proceso independiente', flush=True)

    @staticmethod
    def _stop_process(proc):
        if proc is None:
            return
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        else:
            proc.wait()

    def _command(self, request):
        if request == 'STATUS':
            with self.lock:
                return self.state

        if request == 'PAUSE':
            with self.lock:
                if self.state == 'paused':
                    return 'OK'
                if self.state != 'waiting':
                    return 'BUSY'
                # Impedir que el hilo principal interprete el botón como
                # una orden de arranque mientras liberamos el pin.
                self.state = 'paused'
                proc, self.waiter = self.waiter, None
            # Esperar la TERMINACION del proceso antes de responder OK.
            self._stop_process(proc)
            print('[LAUNCHER] Espera detenida: GPIO24 libre para V7 manual', flush=True)
            return 'OK'

        if request == 'RESUME':
            with self.lock:
                if self.state == 'paused':
                    self._spawn_waiter()
                    return 'OK'
                return 'OK' if self.state == 'waiting' else 'BUSY'

        return 'ERROR'

    def _socket_server(self):
        while True:
            try:
                conn, _ = self.server.accept()
                with conn:
                    conn.settimeout(3)
                    req = conn.recv(32).decode('utf-8', 'replace').strip().upper()
                    answer = self._command(req)
                    conn.sendall((answer + '\n').encode('utf-8'))
            except OSError as exc:
                print(f'[LAUNCHER] Socket: {exc}', flush=True)

    def _setup_socket(self):
        RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
        if SOCKET.exists():
            check = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                check.settimeout(1)
                check.connect(str(SOCKET))
            except OSError:
                SOCKET.unlink()
            else:
                print('[LAUNCHER] Ya existe otra instancia; saliendo.', flush=True)
                return False
            finally:
                check.close()

        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(SOCKET))
        os.chmod(SOCKET, 0o600)
        self.server.listen(4)
        threading.Thread(target=self._socket_server, daemon=True).start()
        return True

    def run(self):
        if not self._setup_socket():
            return
        try:
            with self.lock:
                self._spawn_waiter()
            while True:
                with self.lock:
                    state, proc = self.state, self.waiter
                if state != 'waiting' or proc is None:
                    time.sleep(0.12)
                    continue
                code = proc.poll()
                if code is None:
                    time.sleep(0.12)
                    continue

                with self.lock:
                    # La pausa manual puede haber ganado la carrera.
                    if self.state != 'waiting' or self.waiter is not proc:
                        continue
                    self.waiter = None
                    if code == 0:
                        self.state = 'running'
                    else:
                        self.state = 'retrying'

                if code == 0:
                    # El hijo que tenia GPIO24 YA TERMINO; ningun proceso
                    # del launcher tiene reservado un GPIO durante la V7.
                    print('[LAUNCHER] Pulsacion recibida; GPIO liberado, iniciando V7', flush=True)
                    env = os.environ.copy()
                    env['RTL_FROM_BUTTON'] = '1'
                    try:
                        subprocess.run([str(RUN_SCRIPT)], cwd=str(ROOT), env=env,
                                       check=False)
                    except Exception as exc:
                        print(f'[LAUNCHER] Error al ejecutar V7: {exc!r}', flush=True)
                    with self.lock:
                        if self.state == 'running':
                            self._spawn_waiter()
                else:
                    print(f'[LAUNCHER] Espera GPIO terminó con error {code}; reintento en 2 s',
                          flush=True)
                    time.sleep(2)
                    with self.lock:
                        if self.state == 'retrying':
                            self._spawn_waiter()
        finally:
            with self.lock:
                proc, self.waiter = self.waiter, None
            self._stop_process(proc)
            if self.server is not None:
                self.server.close()
            if SOCKET.exists():
                SOCKET.unlink()


if __name__ == '__main__':
    Launcher().run()
