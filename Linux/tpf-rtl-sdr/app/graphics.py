import csv

from matplotlib.patches import Rectangle

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MultipleLocator
from matplotlib.widgets import Slider, TextBox, Button

from config import (
    MIN_FREQ_HZ,
    MAX_FREQ_HZ,
    GAIN_0_DB,
    GAIN_48_DB,
    Y_MIN_INIT,
    Y_MAX_INIT,
    FREQ_STEP_MHZ_INIT,
    PEAK_CSV_PATH,
)
from operations import now_iso_local
from windowing import show_fullscreen


class SpectrumGUI:
    """
    Interfaz gráfica y callbacks.

    Recibe un SpectrumAnalyzer y usa sus métodos para modificar el SDR.
    El procesamiento de señal permanece en operations.py.
    """
    # Función de inicialización
    def __init__(self, analyzer):
        self.analyzer = analyzer

        self.fig, self.ax = plt.subplots(figsize=(18, 5))
        plt.subplots_adjust(left=0.08, right=0.78, bottom=0.18)
        self.fig.canvas.mpl_connect("resize_event", self._on_window_resize)

        self.line = None
        self.freqs_w = None
        self.correction_w = None

        self.center_line = None
        self.center_text = None

        self.freq_slider = None
        self.freq_box = None
        self.ymin_slider = None
        self.ymax_slider = None

        self.peak_enabled = False
        self.peak_span_pct = 0.0
        self.peak_button = None
        self.peak_slider = None
        self.peak_value_box = None
        self.peak_marker = None
        self.ax_peak_value = None
        self.peak_search_left = None
        self.peak_search_right = None

        self.freq_minus_button = None
        self.freq_plus_button = None
        self.freq_step_box = None
        self.freq_step_mhz = FREQ_STEP_MHZ_INIT

        self.peak_print_button = None
        self.latest_peak_freq_mhz = None
        self.latest_peak_power_db = None

        self.plot_background = None
        self.peak_background = None

        self.gain_button = None
        self.saturation_text = None

        # Cruceta: seleccion visual de herramienta (sin tocar Welch).
        self.exit_button = None
        self.nav_controls = []
        self.nav_index = 0
        self.nav_outline = None
        self.nav_freq_steps_mhz = (0.001, 0.01, 0.1, 1.0, 10.0)

    # Función de configuración gráfica
    def setup_plot(self):
        # Creación del eje X
        self.freqs_w = self.analyzer.make_freq_axis()
        self.correction_w = self.analyzer.make_correction_axis(self.freqs_w)

        (self.line,) = self.ax.plot(
            self.freqs_w,
            np.full_like(self.freqs_w, -140.0),
            animated=True,
        )

        # Grilla XY
        self.ax.set_xlabel("Frecuencia (MHz)")
        self.ax.set_ylabel("PSD (dB)")
        self.ax.set_xlim(self.freqs_w[0], self.freqs_w[-1])
        self.ax.set_ylim(Y_MIN_INIT, Y_MAX_INIT)
        self.ax.xaxis.set_major_locator(MultipleLocator(0.1))
        self.ax.grid(True, alpha=0.3)

        # Fc
        center_mhz = self.analyzer.current_center_hz / 1e6

        self.center_line = self.ax.axvline(
            center_mhz,
            color="red",
            linewidth=1.5,
        )

        # Límite inferior del rango de búsqueda del pico
        self.peak_search_left = self.ax.axvline(
            center_mhz,
            linestyle="--",
            linewidth=1.0,
            alpha=0.35,
            visible=False,
        )

        # Límite superior del rango de búsqueda del pico
        self.peak_search_right = self.ax.axvline(
            center_mhz,
            linestyle="--",
            linewidth=1.0,
            alpha=0.35,
            visible=False,
        )

        # Cuadro del falor de Fc
        self.center_text = self.ax.text(
            center_mhz,
            self.ax.get_ylim()[1] - 3,
            f"{center_mhz:.4f} MHz",
            color="red",
            ha="center",
            va="top",
            fontsize=9,
            bbox=dict(
                facecolor="white",
                edgecolor="red",
                alpha=0.8,
            ),
        )

        # Punto del pico
        (self.peak_marker,) = self.ax.plot(
            [],
            [],
            marker="o",
            markersize=7,
            linestyle="None",
            color="red",
            animated=True,
        )

        # Título
        self.ax.set_title(
            f"Welch en vivo — fs={self.analyzer.fs/1e6:.1f} MS/s | "
            f"fc={center_mhz:.4f} MHz | "
            f"gain={self.analyzer.current_gain_db} dB"
        )

        # Slider vertical frecuencia central.
        ax_freq_slider = plt.axes([0.82, 0.25, 0.03, 0.60])
        self.freq_slider = Slider(
            ax=ax_freq_slider,
            label="Fc MHz",
            valmin=MIN_FREQ_HZ / 1e6,
            valmax=MAX_FREQ_HZ / 1e6,
            valinit=center_mhz,
            orientation="vertical",
            dragging=False,
        )

        # Caja numérica frecuencia central.
        ax_freq_box = plt.axes([0.81, 0.12, 0.045, 0.05])
        self.freq_box = TextBox(
            ax_freq_box,
            " ",
            initial=f"{center_mhz:.4f}",
        )

        # Botones de frecuencia.
        ax_freq_minus = plt.axes([0.805, 0.060, 0.022, 0.045])
        self.freq_minus_button = Button(ax_freq_minus, "−")

        ax_freq_plus = plt.axes([0.833, 0.060, 0.022, 0.045])
        self.freq_plus_button = Button(ax_freq_plus, "+")

        # Step de frecuencia.
        ax_freq_step = plt.axes([0.810, 0.005, 0.045, 0.040])
        self.freq_step_box = TextBox(
            ax_freq_step,
            "Step MHz",
            initial=f"{self.freq_step_mhz:.6f}",
        )

        # Slider Y max.
        ax_ymax_slider = plt.axes([0.90, 0.25, 0.03, 0.60])
        self.ymax_slider = Slider(
            ax=ax_ymax_slider,
            label="Y max",
            valmin=-100,
            valmax=20,
            valinit=Y_MAX_INIT,
            orientation="vertical",
        )

        # Slider Y min.
        ax_ymin_slider = plt.axes([0.95, 0.25, 0.03, 0.60])
        self.ymin_slider = Slider(
            ax=ax_ymin_slider,
            label="Y min",
            valmin=-160,
            valmax=0,
            valinit=Y_MIN_INIT,
            orientation="vertical",
        )

        # Peak Finder.
        ax_peak_button = plt.axes([0.86, 0.12, 0.04, 0.05])
        self.peak_button = Button(ax_peak_button, "Peak OFF")

        ax_peak_print = plt.axes([0.91, 0.12, 0.04, 0.05])
        self.peak_print_button = Button(ax_peak_print, "Print")

        self.ax_peak_value = plt.axes([0.86, 0.06, 0.11, 0.05])
        self.ax_peak_value.set_axis_off()

        peak_value_rect = plt.Rectangle(
            (0, 0),
            1,
            1,
            transform=self.ax_peak_value.transAxes,
            fill=False,
            edgecolor="black",
            linewidth=1,
        )
        self.ax_peak_value.add_patch(peak_value_rect)

        self.peak_value_box = self.ax_peak_value.text(
            0.5,
            0.5,
            "---",
            ha="center",
            va="center",
            transform=self.ax_peak_value.transAxes,
            animated=True,
        )

        self.ax_peak_value.set_xticks([])
        self.ax_peak_value.set_yticks([])

        ax_peak_slider = plt.axes([0.86, 0.25, 0.03, 0.60])
        self.peak_slider = Slider(
            ax=ax_peak_slider,
            label="Peak %",
            valmin=0,
            valmax=100,
            valinit=0,
            orientation="vertical",
        )
        self.peak_slider.set_active(False)
        self.peak_slider.ax.set_facecolor("0.85")

        # Switch de ganancia.
        ax_gain_button = plt.axes([0.91, 0.005, 0.05, 0.05])
        self.gain_button = Button(
            ax_gain_button,
            f"Gain {self.analyzer.current_gain_db} dB",
        )

        # Botón de salida, alcanzable por mouse y por cruceta.
        ax_exit = plt.axes([0.90, 0.91, 0.075, 0.055])
        self.exit_button = Button(ax_exit, "Salir")

        # Saturación ADC.
        self.saturation_text = self.ax.text(
            0.5,
            0.95,
            "SATURACIÓN ADC",
            transform=self.ax.transAxes,
            ha="center",
            va="top",
            fontsize=12,
            fontweight="bold",
            color="red",
            bbox=dict(
                facecolor="white",
                edgecolor="red",
                linewidth=2,
            ),
            visible=False,
            animated=True,
        )

        # Callbacks.
        self.gain_button.on_clicked(self.on_gain_button_clicked)
        self.freq_slider.on_changed(self.on_freq_slider_change)
        self.freq_box.on_submit(self.on_freq_box_submit)
        self.ymin_slider.on_changed(self.on_y_change)
        self.ymax_slider.on_changed(self.on_y_change)
        self.peak_button.on_clicked(self.on_peak_button_clicked)
        self.peak_slider.on_changed(self.on_peak_slider_change)
        self.freq_minus_button.on_clicked(self.on_freq_minus_clicked)
        self.freq_plus_button.on_clicked(self.on_freq_plus_clicked)
        self.freq_step_box.on_submit(self.on_freq_step_submit)
        self.peak_print_button.on_clicked(self.on_peak_print_clicked)
        self.exit_button.on_clicked(self.on_exit_clicked)

        self.update_plot_mode()
        self.setup_navigation()

    # =========================================================
    # NAVEGACIÓN MEDIANTE CRUCETA DIGITAL (5 GPIO)
    # =========================================================
    def setup_navigation(self):
        # Cada entrada representa una herramienta, no necesariamente
        # un único widget. La distribución original se conserva.
        self.nav_controls = [
            ("frecuencia", [
                self.freq_slider.ax, self.freq_box.ax,
                self.freq_minus_button.ax, self.freq_plus_button.ax,
            ]),
            ("paso", [self.freq_step_box.ax]),
            ("ganancia", [self.gain_button.ax]),
            ("y_max", [self.ymax_slider.ax]),
            ("y_min", [self.ymin_slider.ax]),
            ("peak", [self.peak_button.ax]),
            ("rango_peak", [self.peak_slider.ax]),
            ("guardar", [self.peak_print_button.ax]),
            ("salir", [self.exit_button.ax]),
        ]
        self.nav_index = 0
        self._update_nav_outline(redraw=False)

    def _update_nav_outline(self, redraw=True):
        # El marco es un artista estático en coordenadas de figura:
        # se actualiza SOLAMENTE cuando cambia la selección.
        if self.nav_outline is not None:
            self.nav_outline.remove()
            self.nav_outline = None

        _, axes = self.nav_controls[self.nav_index]
        positions = [axis.get_position() for axis in axes]
        padding = 0.004
        x0 = max(0.0, min(pos.x0 for pos in positions) - padding)
        y0 = max(0.0, min(pos.y0 for pos in positions) - padding)
        x1 = min(1.0, max(pos.x1 for pos in positions) + padding)
        y1 = min(1.0, max(pos.y1 for pos in positions) + padding)

        self.nav_outline = Rectangle(
            (x0, y0), x1 - x0, y1 - y0,
            transform=self.fig.transFigure,
            fill=False, edgecolor="#E68A00", linewidth=2.7,
            zorder=100, clip_on=False,
        )
        self.fig.add_artist(self.nav_outline)
        if redraw:
            self.full_redraw()

    def handle_navigation(self, event):
        """Llamar desde el hilo principal de Matplotlib, nunca desde GPIO."""
        event = event.upper()
        if event == "UP":
            self.nav_index = (self.nav_index - 1) % len(self.nav_controls)
            self._update_nav_outline()
        elif event == "DOWN":
            self.nav_index = (self.nav_index + 1) % len(self.nav_controls)
            self._update_nav_outline()
        elif event in ("LEFT", "RIGHT"):
            self._adjust_selected(-1 if event == "LEFT" else 1)
        elif event == "CENTER":
            self._activate_selected()

    def _adjust_selected(self, direction):
        name, _ = self.nav_controls[self.nav_index]
        if name == "frecuencia":
            self.change_center_frequency(direction)

        elif name == "paso":
            options = self.nav_freq_steps_mhz
            # Valor manual fuera del conjunto: se busca el próximo
            # paso mayor/menor sin perder el funcionamiento del TextBox.
            actual = self.freq_step_mhz
            if direction > 0:
                nuevo = next((v for v in options if v > actual + 1e-10), options[-1])
            else:
                nuevo = next((v for v in reversed(options) if v < actual - 1e-10), options[0])
            if abs(nuevo - actual) > 1e-10:
                self.freq_step_mhz = nuevo
                previous_event_state = self.freq_step_box.eventson
                self.freq_step_box.eventson = False
                try:
                    self.freq_step_box.set_val(f"{nuevo:.6f}")
                finally:
                    self.freq_step_box.eventson = previous_event_state
                self.full_redraw()

        elif name == "ganancia":
            self.on_gain_button_clicked(None)

        elif name == "y_max":
            next_val = min(20, self.ymax_slider.val + direction * 5)
            if next_val > self.ymin_slider.val:
                self.ymax_slider.set_val(next_val)

        elif name == "y_min":
            next_val = max(-160, self.ymin_slider.val + direction * 5)
            if next_val < self.ymax_slider.val:
                self.ymin_slider.set_val(next_val)

        elif name == "peak":
            self.on_peak_button_clicked(None)

        elif name == "rango_peak" and self.peak_enabled:
            next_val = max(0, min(100, self.peak_slider.val + direction * 5))
            self.peak_slider.set_val(next_val)

    def _activate_selected(self):
        name, _ = self.nav_controls[self.nav_index]
        if name == "ganancia":
            self.on_gain_button_clicked(None)
        elif name == "peak":
            self.on_peak_button_clicked(None)
        elif name == "guardar":
            self.on_peak_print_clicked(None)
        elif name == "salir":
            self.on_exit_clicked(None)
        # En sliders, LEFT/RIGHT cambia el valor; CENTER no es necesario.

    def on_exit_clicked(self, _):
        # main.py liberará el RTL-SDR al cerrarse la figura.
        plt.close(self.fig)

    # Función que reconstruye el eje X 
    def update_freq_axis(self):
        self.freqs_w = self.analyzer.make_freq_axis()
        self.correction_w = self.analyzer.make_correction_axis(self.freqs_w)

        self.line.set_xdata(self.freqs_w)
        self.ax.set_xlim(self.freqs_w[0], self.freqs_w[-1])

        center_mhz = self.analyzer.current_center_hz / 1e6

        self.center_line.set_xdata([center_mhz, center_mhz])
        self.center_text.set_position(
            (center_mhz, self.ax.get_ylim()[1] - 3)
        )
        self.center_text.set_text(f"{center_mhz:.4f} MHz")

    # Función que modifica las lineas del rango de busqueda del pico
    def update_peak_search_lines(self):
        center_mhz = self.analyzer.current_center_hz / 1e6
        full_span_mhz = self.freqs_w[-1] - self.freqs_w[0]

        requested_span_mhz = (
            full_span_mhz * (self.peak_span_pct / 100.0)
        )
        half_span_mhz = requested_span_mhz / 2.0

        left_mhz = center_mhz - half_span_mhz
        right_mhz = center_mhz + half_span_mhz

        self.peak_search_left.set_xdata([left_mhz, left_mhz])
        self.peak_search_right.set_xdata([right_mhz, right_mhz])

        visible = self.peak_enabled and self.peak_span_pct > 0

        self.peak_search_left.set_visible(visible)
        self.peak_search_right.set_visible(visible)

    def _on_window_resize(self, _):
        # Evita reutilizar imágenes de fondo capturadas a otro tamaño.
        self.plot_background = None
        self.peak_background = None

    # Función que redibuja por completo todos los componentes del plot
    def full_redraw(self):
        self.fig.canvas.draw()

        self.plot_background = self.fig.canvas.copy_from_bbox(
            self.ax.bbox
        )

        self.peak_background = self.fig.canvas.copy_from_bbox(
            self.ax_peak_value.bbox
        )

    # Función que actualiza Fc
    def set_center_freq_mhz(self, freq_mhz):
        center_mhz = self.analyzer.set_center_frequency_mhz(freq_mhz)

        previous_event_state = self.freq_box.eventson
        self.freq_box.eventson = False
        self.freq_box.set_val(f"{center_mhz:.4f}")
        self.freq_box.eventson = previous_event_state

        self.update_freq_axis()
        self.update_peak_search_lines()
        self.update_plot_mode()
        self.full_redraw()

    # Función que se ejecuta al variar Fc mediante barra gráfica
    def on_freq_slider_change(self, val):
        self.set_center_freq_mhz(val)

    # Función que se ejecuta al variar Fc mediante valor numérico en caja
    def on_freq_box_submit(self, text):
        try:
            val = float(text)

            val = max(MIN_FREQ_HZ / 1e6, val)
            val = min(MAX_FREQ_HZ / 1e6, val)

            self.freq_slider.set_val(val)

        except ValueError:
            print("[ERROR] Frecuencia inválida:", text, flush=True)

    # Función que se ejecuta al variar los limites de Y mediante barra gráfica
    def on_y_change(self, _):
        ymin = self.ymin_slider.val
        ymax = self.ymax_slider.val

        if ymin >= ymax:
            return

        self.ax.set_ylim(ymin, ymax)

        self.center_text.set_position(
            (self.analyzer.current_center_hz / 1e6, ymax - 3)
        )

        self.full_redraw()

    # Función que se ejecuta al variar Fc-step mediante valor numérico en caja
    def on_freq_step_submit(self, text):
        try:
            new_step = float(text)

            if new_step <= 0:
                raise ValueError

            self.freq_step_mhz = new_step

            print(
                f"[SDR] Step de frecuencia = "
                f"{self.freq_step_mhz:.6f} MHz",
                flush=True,
            )

        except ValueError:
            print(
                "[ERROR] El step debe ser un número mayor que cero",
                flush=True,
            )

            previous_event_state = self.freq_step_box.eventson
            self.freq_step_box.eventson = False
            self.freq_step_box.set_val(
                f"{self.freq_step_mhz:.6f}"
            )
            self.freq_step_box.eventson = previous_event_state

    # Función que se ejecuta al variar Fc mediante botones +/-
    def change_center_frequency(self, direction):
        current_mhz = self.analyzer.current_center_hz / 1e6
        new_mhz = current_mhz + direction * self.freq_step_mhz

        new_mhz = max(MIN_FREQ_HZ / 1e6, new_mhz)
        new_mhz = min(MAX_FREQ_HZ / 1e6, new_mhz)

        self.freq_slider.set_val(new_mhz)

    # Función que se ejecuta al bajar Fc mediante boton -
    def on_freq_minus_clicked(self, _):
        self.change_center_frequency(-1)

    # Función que se ejecuta al subir Fc mediante boton +
    def on_freq_plus_clicked(self, _):
        self.change_center_frequency(+1)

    # Función que se ejecuta al clickear el boton de guardar pico
    def on_peak_print_clicked(self, _):
        if not self.peak_enabled:
            print(
                "[PEAK CSV] Activá Peak Finder antes de guardar",
                flush=True,
            )
            return

        if (
            self.latest_peak_freq_mhz is None or
            self.latest_peak_power_db is None
        ):
            print(
                "[PEAK CSV] Todavía no hay un pico válido",
                flush=True,
            )
            return

        PEAK_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
        file_exists = PEAK_CSV_PATH.exists()

        row = {
            "timestamp": now_iso_local(),
            "center_frequency_mhz":
                self.analyzer.current_center_hz / 1e6,
            "peak_frequency_mhz":
                self.latest_peak_freq_mhz,
            "peak_power_db":
                self.latest_peak_power_db,
            "search_span_percent":
                self.peak_span_pct,
            "ppm_correction":
                self.analyzer.current_ppm,
        }

        with PEAK_CSV_PATH.open(
            "a",
            newline="",
            encoding="utf-8",
        ) as csv_file:
            writer = csv.DictWriter(
                csv_file,
                fieldnames=row.keys(),
            )

            if not file_exists:
                writer.writeheader()

            writer.writerow(row)

        print(
            "[PEAK CSV] Guardado: "
            f"f={self.latest_peak_freq_mhz:.6f} MHz, "
            f"nivel={self.latest_peak_power_db:.2f} dB",
            flush=True,
        )

    # Función que se ejecuta al cambiar Gain mediante boton
    def on_gain_button_clicked(self, _):
        if not self.analyzer.toggle_gain():
            return

        # Recalcula la corrección correspondiente a 0 o 48 dB.
        self.update_freq_axis()

        self.gain_button.label.set_text(
            f"Gain {self.analyzer.current_gain_db} dB"
        )

        self.update_plot_mode()
        self.full_redraw()

    # Función que se ejecuta al cambiar el modo de operación (NORMAL/DS)
    def update_plot_mode(self):
        if self.analyzer.is_direct_sampling():
            self.ax.set_title(
                f"Welch en vivo — "
                f"fs={self.analyzer.fs/1e6:.1f} MS/s | "
                f"fc={self.analyzer.current_center_hz/1e6:.4f} MHz | "
                f"Direct Sampling Q | NO CALIBRADO"
            )

            self.ax.tick_params(
                axis="y",
                labelleft=False,
            )

            self.ax.set_ylabel("Amplitud relativa")

        else:
            self.ax.set_title(
                f"Welch en vivo — "
                f"fs={self.analyzer.fs/1e6:.1f} MS/s | "
                f"fc={self.analyzer.current_center_hz/1e6:.4f} MHz | "
                f"gain={self.analyzer.current_gain_db} dB"
            )

            self.ax.tick_params(
                axis="y",
                labelleft=True,
            )

            self.ax.set_ylabel("Potencia [dBm]")

    # Función que se ejecuta al activar peak finder mediante botón
    def on_peak_button_clicked(self, _):
        self.peak_enabled = not self.peak_enabled

        if self.peak_enabled:
            self.peak_button.label.set_text("Peak ON")
            self.peak_slider.set_active(True)
            self.peak_slider.ax.set_facecolor("white")
            print("[PEAK] habilitado", flush=True)

        else:
            self.peak_button.label.set_text("Peak OFF")
            self.peak_slider.set_active(False)
            self.peak_slider.ax.set_facecolor("0.85")

            self.peak_value_box.set_text("---")
            self.peak_marker.set_data([], [])

            self.latest_peak_freq_mhz = None
            self.latest_peak_power_db = None

            print("[PEAK] deshabilitado", flush=True)

        self.update_peak_search_lines()
        self.full_redraw()

    # Función que se ejecuta al variar el rango de busqueda del pico mediante barra gráfica
    def on_peak_slider_change(self, val):
        self.peak_span_pct = float(val)

        print(
            f"[PEAK] ancho de búsqueda = "
            f"{self.peak_span_pct:.1f} %",
            flush=True,
        )

        self.update_peak_search_lines()
        self.full_redraw()

    # Función que actualiza el valor del pico en la caja
    def update_peak_finder(self, mag_db):
        if not self.peak_enabled:
            self.latest_peak_freq_mhz = None
            self.latest_peak_power_db = None
            return

        center_mhz = self.analyzer.current_center_hz / 1e6
        full_span_mhz = self.freqs_w[-1] - self.freqs_w[0]

        requested_span_mhz = (
            full_span_mhz * (self.peak_span_pct / 100.0)
        )

        if requested_span_mhz <= 0:
            idx_center = np.argmin(
                np.abs(self.freqs_w - center_mhz)
            )
            search_idx = np.array([idx_center])
        else:
            half_span = requested_span_mhz / 2.0

            mask = (
                np.abs(self.freqs_w - center_mhz) <= half_span
            )
            search_idx = np.where(mask)[0]

        if len(search_idx) == 0:
            self.latest_peak_freq_mhz = None
            self.latest_peak_power_db = None
            self.peak_marker.set_data([], [])
            return

        local_mag = mag_db[search_idx]
        local_max_pos = np.argmax(local_mag)
        idx_peak = search_idx[local_max_pos]

        self.latest_peak_freq_mhz = float(
            self.freqs_w[idx_peak]
        )
        self.latest_peak_power_db = float(
            mag_db[idx_peak]
        )

        self.peak_value_box.set_text(
            f"{self.latest_peak_freq_mhz:.4f} MHz / "
            f"{self.latest_peak_power_db:.1f} dB"
        )

        self.peak_marker.set_data(
            [self.latest_peak_freq_mhz],
            [self.latest_peak_power_db],
        )

    # Función que verifica estado activo de la ventana gráfica
    def is_open(self):
        return plt.fignum_exists(self.fig.number)

    # Función que activa el plot
    def show(self):
        plt.show(block=False)
        show_fullscreen(self.fig)
        self.full_redraw()

    # Función que redibuja unicamente las componentes dinámicas del gráfico
    def update_display(self, mag_db_corrected, adc_saturated):
        if self.plot_background is None or self.peak_background is None:
            self.full_redraw()

        # Datos del espectro.
        self.line.set_ydata(mag_db_corrected)

        # Peak Finder.
        self.update_peak_finder(mag_db_corrected)

        # Definir visibilidad antes de dibujar.
        self.saturation_text.set_visible(adc_saturated)

        # =========================
        # GRÁFICO PRINCIPAL
        # =========================
        self.fig.canvas.restore_region(self.plot_background)

        self.ax.draw_artist(self.line)

        if self.peak_enabled:
            self.ax.draw_artist(self.peak_marker)

        if adc_saturated:
            self.ax.draw_artist(self.saturation_text)

        self.fig.canvas.blit(self.ax.bbox)

        # =========================
        # VALOR DEL PEAK
        # =========================
        if self.peak_enabled:
            self.fig.canvas.restore_region(self.peak_background)
            self.ax_peak_value.draw_artist(self.peak_value_box)
            self.fig.canvas.blit(self.ax_peak_value.bbox)

        self.fig.canvas.flush_events()
