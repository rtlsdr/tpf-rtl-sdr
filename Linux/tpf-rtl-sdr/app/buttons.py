"""Lectura de cruceta digital con 5 contactos a masa.

Los callbacks de gpiozero NO dibujan la GUI. Sólo colocan
un evento en una cola thread-safe, consumida por main.py.
"""
from queue import Empty, Full, Queue

from gpiozero import Button


class CrucetaGPIO:
    PINS = {
        "UP": 17,       # pin físico 11
        "DOWN": 27,     # pin físico 13
        "LEFT": 22,     # pin físico 15
        "RIGHT": 23,    # pin físico 16
        "CENTER": 24,   # pin físico 18
    }

    def __init__(self):
        self._queue = Queue(maxsize=32)
        self._buttons = []
        try:
            for name, pin in self.PINS.items():
                button = Button(pin, pull_up=True, bounce_time=0.05)
                button.when_pressed = (lambda direction=name: self._put(direction))
                self._buttons.append(button)
        except Exception:
            self.close()
            raise

    def _put(self, direction):
        try:
            self._queue.put_nowait(direction)
        except Full:
            pass  # Un backlog de pulsaciones nunca debe frenar al SDR.

    def pending(self, max_events=8):
        for _ in range(max_events):
            try:
                yield self._queue.get_nowait()
            except Empty:
                return

    def close(self):
        for button in self._buttons:
            button.close()
        self._buttons.clear()
