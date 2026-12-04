"""Pantalla inicial de calibración, operable con los 5 GPIO de la cruceta.

No se lee de stdin. Se mantiene una alternativa con mouse y teclado
para poder probar o recuperar el control si no están disponibles los GPIO.
"""

from queue import Empty, Queue
from threading import Thread
import time

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from config import KAL_BANDS, DEFAULT_PPM
from operations import load_saved_ppm, scan_best_channel, kal_once, save_ppm
from windowing import show_fullscreen


class CalibrationStartup:
    BG = "#101827"
    PANEL = "#19253A"
    BORDER = "#34465E"
    SELECTED = "#E79C36"
    TEXT = "#EEF3FC"
    MUTED = "#B8C6DB"

    def __init__(self, cruceta):
        self.cruceta = cruceta
        self.stage = "question"  # question -> band -> scanning -> result
        self.question_index = 0  # Por defecto: No, usar el PPM guardado.
        self.band_index = 0      # Por defecto: GSM850.
        self.bands = [KAL_BANDS[str(i)] for i in range(1, 6)]
        self.result = None      # (ppm, attempted_calibration) o None si cancela
        self.ready_at = None
        self.status = ""
        self._events = Queue()
        self._click_regions = []

        self.fig, self.ax = plt.subplots(figsize=(12, 7), facecolor=self.BG)
        self.fig.canvas.manager.set_window_title("RTL-SDR | Inicio")
        self.fig.subplots_adjust(0, 0, 1, 1)
        self.ax.set_position([0, 0, 1, 1])
        self.ax.set_xlim(0, 1)
        self.ax.set_ylim(0, 1)
        self.ax.set_axis_off()
        self.fig.canvas.mpl_connect("key_press_event", self._on_key)
        self.fig.canvas.mpl_connect("button_press_event", self._on_click)
        self._render()

    def _label(self, x, y, value, size=16, color=None, weight="normal", ha="center"):
        return self.ax.text(
            x, y, value, fontsize=size, fontweight=weight,
            color=color or self.TEXT, ha=ha, va="center",
            transform=self.ax.transAxes,
        )

    def _card(self, x, y, w, h, title, caption, selected=False, value=None):
        patch = FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.012,rounding_size=0.02",
            facecolor=self.PANEL,
            edgecolor=self.SELECTED if selected else self.BORDER,
            linewidth=3.0 if selected else 1.4,
            transform=self.ax.transAxes,
        )
        self.ax.add_patch(patch)
        self._label(x + 0.035, y + h*0.61, title, size=20,
                    weight="bold" if selected else "normal", ha="left")
        self._label(x + 0.035, y + h*0.27, caption, size=12,
                    color=self.MUTED, ha="left")
        if value is not None:
            self._click_regions.append((patch, value))

    def _render(self):
        self.ax.clear()
        self.ax.set_xlim(0, 1)
        self.ax.set_ylim(0, 1)
        self.ax.set_axis_off()
        self._click_regions = []
        self._label(0.5, 0.89, "ANALIZADOR DE ESPECTRO", size=28, weight="bold")
        self._label(0.5, 0.825, "RTL-SDR · Raspberry Pi", size=15,
                    color=self.MUTED)

        if self.stage == "question":
            self._label(0.5, 0.72, "¿Calibrar el reloj antes de iniciar?", size=22)
            self._card(0.19, 0.43, 0.62, 0.12,
                       "NO — Usar PPM guardado", "Iniciar sin buscar estaciones GSM",
                       self.question_index == 0, ("question", 0))
            self._card(0.19, 0.25, 0.62, 0.12,
                       "SÍ — Calibrar con Kalibrate", "Elegir una banda GSM",
                       self.question_index == 1, ("question", 1))
            self._label(0.5, 0.11,
                        "↑ / ↓ Seleccionar    ·    ● Confirmar", size=13,
                        color=self.MUTED)

        elif self.stage == "band":
            self._label(0.5, 0.74, "Seleccionar banda para Kalibrate", size=22)
            for i, band in enumerate(self.bands):
                caption = "Sugerida para Argentina" if i == 0 else ""
                y = 0.615 - i * 0.115
                self._card(0.25, y, 0.50, 0.088, band, caption,
                           self.band_index == i, ("band", i))
            self._label(0.5, 0.055,
                        "↑ / ↓ Elegir banda    ·    ● Confirmar    ·    ← Volver",
                        size=13, color=self.MUTED)

        elif self.stage == "scanning":
            self._label(0.5, 0.69, "CALIBRACIÓN EN PROGRESO", size=23,
                        weight="bold")
            self._label(0.5, 0.52, self.status, size=18)
            self._label(0.5, 0.34,
                        "La búsqueda puede tardar varios minutos.",
                        size=15, color=self.MUTED)
            self._label(0.5, 0.22,
                        "No desconectar el RTL-SDR durante la medición.",
                        size=13, color=self.MUTED)

        elif self.stage == "result":
            self._label(0.5, 0.67, self.status, size=21, weight="bold")
            if self.result is not None:
                self._label(0.5, 0.47, f"Corrección: {self.result[0]:+.3f} ppm",
                            size=25, color=self.SELECTED)
            self._label(0.5, 0.27, "Iniciando analizador...", size=15,
                        color=self.MUTED)

        self.fig.canvas.draw_idle()

    def _fallback_ppm(self):
        saved = load_saved_ppm()
        return saved if saved is not None else DEFAULT_PPM

    def _complete(self, ppm, calibrated, message, delay=1.4):
        self.result = (float(ppm), calibrated)
        self.status = message
        self.stage = "result"
        self.ready_at = time.monotonic() + delay
        self._render()

    def _scan_worker(self, band):
        # Ninguna operación de Matplotlib en este hilo.
        try:
            self._events.put(("status", f"Buscando estaciones en {band}..."))
            channel = scan_best_channel(band, timeout_s=120)
            if channel is None:
                self._events.put(("complete", None))
                return
            self._events.put(("status", f"Midiendo PPM en canal {channel}..."))
            ppm = kal_once(band, channel, timeout_s=60)
            if ppm is not None:
                save_ppm(ppm)
            self._events.put(("complete", ppm))
        except Exception as exc:
            print(f"[KAL] Error inesperado: {exc!r}", flush=True)
            self._events.put(("complete", None))

    def _select(self):
        if self.stage == "question":
            if self.question_index == 0:
                saved = load_saved_ppm()
                if saved is not None:
                    self._complete(saved, False, "Se utilizará el PPM guardado")
                else:
                    self._complete(DEFAULT_PPM, False, "Se utilizará el PPM predeterminado")
            else:
                self.stage = "band"
                self._render()
        elif self.stage == "band":
            band = self.bands[self.band_index]
            self.stage = "scanning"
            self.status = f"Preparando escaneo de {band}..."
            self._render()
            Thread(target=self._scan_worker, args=(band,), daemon=True).start()

    def navigate(self, direction):
        if self.stage not in ("question", "band"):
            return
        if direction in ("UP", "DOWN"):
            increment = -1 if direction == "UP" else 1
            if self.stage == "question":
                self.question_index = (self.question_index + increment) % 2
            else:
                self.band_index = (self.band_index + increment) % len(self.bands)
            self._render()
        elif direction == "CENTER":
            self._select()
        elif direction == "LEFT" and self.stage == "band":
            self.stage = "question"
            self._render()
        elif direction in ("LEFT", "RIGHT") and self.stage == "question":
            self.question_index = 1 - self.question_index
            self._render()

    def _on_key(self, event):
        directions = {
            "up": "UP", "down": "DOWN", "left": "LEFT",
            "right": "RIGHT", "enter": "CENTER", "return": "CENTER",
            " ": "CENTER",
        }
        action = directions.get(event.key)
        if action is not None:
            self.navigate(action)
        elif event.key == "escape" and self.stage == "band":
            self.navigate("LEFT")
        elif event.key == "escape" and self.stage == "question":
            plt.close(self.fig)

    def _on_click(self, event):
        if self.stage not in ("question", "band") or event.inaxes != self.ax:
            return
        for patch, (which, index) in self._click_regions:
            contains, _ = patch.contains(event)
            if contains:
                if which == "question":
                    self.question_index = index
                else:
                    self.band_index = index
                self._select()
                return

    def run(self):
        plt.show(block=False)
        show_fullscreen(self.fig)
        self.fig.canvas.draw()
        try:
            while True:
                if self.stage != "scanning" and not plt.fignum_exists(self.fig.number):
                    return None  # Ventana cerrada antes de iniciar el analizador.

                if self.cruceta is not None:
                    for event in self.cruceta.pending(max_events=8):
                        self.navigate(event)

                while True:
                    try:
                        name, value = self._events.get_nowait()
                    except Empty:
                        break
                    if name == "status":
                        self.status = value
                        self._render()
                    elif name == "complete":
                        if value is not None:
                            self._complete(value, True,
                                           "Calibración completada", delay=2.0)
                        else:
                            saved = load_saved_ppm()
                            if saved is not None:
                                self._complete(saved, True,
                                               "Sin calibración: usando PPM guardado",
                                               delay=2.5)
                            else:
                                self._complete(DEFAULT_PPM, True,
                                               "Sin calibración: usando PPM predeterminado",
                                               delay=2.5)

                if self.stage == "result" and time.monotonic() >= self.ready_at:
                    return self.result

                plt.pause(0.05)
        finally:
            if plt.fignum_exists(self.fig.number):
                plt.close(self.fig)


def choose_startup_ppm(cruceta):
    """Devuelve (ppm, se_intentó_calibrar), o None si el usuario canceló."""
    return CalibrationStartup(cruceta).run()
