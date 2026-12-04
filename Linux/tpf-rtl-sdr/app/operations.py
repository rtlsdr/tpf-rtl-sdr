import datetime as dt
import re
import subprocess
import time

import numpy as np
from rtlsdr import RtlSdr

from config import (
    KAL_BANDS,
    KAL_GAIN,
    MIN_FREQ_HZ,
    MAX_FREQ_HZ,
    DIRECT_SAMPLING_LIMIT_HZ,
    INITIAL_CENTER_FREQ_HZ,
    SAMPLE_RATE_HZ,
    GAIN_0_DB,
    GAIN_48_DB,
    DEFAULT_PPM,
    SEG,
    STEP,
    WIN,
    WIN_POW,
    N,
    IQ_DC_OFFSET,
    MUESTRAS_TRANSITORIO,
    CALIB_0_PATH,
    CALIB_48_PATH,
    PPM_FILE_PATH,
)


def now_iso_local():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")

# Carga las curvas de corrección guardadas en memoria
def load_calibration(path):
    data = np.loadtxt(path, delimiter=",", skiprows=1)

    print("[CAL] Path:", path)
    print("[CAL] Exists:", path.exists())

    freq_cal_mhz = data[:, 0]
    diff_cal_db = data[:, 1]

    return freq_cal_mhz, diff_cal_db

# Permite seleccionar la banda GSM utilizada para Kalibrate
def select_kal_band():
    print("\nSeleccione la banda GSM para la calibración:")
    print("1 - GSM850  (sugerida para Argentina)")
    print("2 - GSM900")
    print("3 - EGSM")
    print("4 - DCS")
    print("5 - PCS")

    while True:
        opcion = input(
            "\nBanda [1-5, Enter = GSM850]: "
        ).strip()

        # Si presiona Enter, usar GSM850
        if opcion == "":
            opcion = "1"

        if opcion in KAL_BANDS:
            band = KAL_BANDS[opcion]
            print(f"[KAL] Banda seleccionada: {band}", flush=True)
            return band

        print("Opción inválida. Ingrese un número entre 1 y 5.")

# Escanea una banda GSM y devuelve el canal de mayor potencia
def scan_best_channel(band, timeout_s=120):
    cmd = [
        "kal",
        "-s", band,
        "-g", str(KAL_GAIN),
    ]

    print(
        "\n[KAL] Buscando canales en banda",
        band,
        "...",
        flush=True,
    )

    print("[KAL] ejecutando:", " ".join(cmd), flush=True)

    try:
        p = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            timeout=timeout_s,
            check=False,
        )

    except subprocess.TimeoutExpired:
        print("[KAL] TIMEOUT durante el escaneo", flush=True)
        return None

    except FileNotFoundError:
        print(
            "[KAL] ERROR: no se encontró el comando 'kal'",
            flush=True,
        )
        return None

    out = (p.stdout or "") + "\n" + (p.stderr or "")

    if p.returncode != 0:
        print(
            "[KAL] ERROR durante el escaneo. "
            f"Returncode: {p.returncode}",
            flush=True,
        )
        print(out, flush=True)
        return None

    matches = re.findall(
        r"chan:\s*(\d+).*?power:\s*([+-]?\d+(?:\.\d+)?)",
        out,
        flags=re.IGNORECASE,
    )

    if not matches:
        print(
            f"[KAL] No se encontraron canales en {band}",
            flush=True,
        )
        print(out, flush=True)
        return None

    channels = [
        (int(chan), float(power))
        for chan, power in matches
    ]

    print("\n[KAL] Canales encontrados:", flush=True)

    for chan, power in channels:
        print(
            f"      Canal {chan}: power = {power:.2f}",
            flush=True,
        )

    best_channel, best_power = max(
        channels,
        key=lambda item: item[1],
    )

    print(
        f"\n[KAL] Canal seleccionado: {best_channel} "
        f"(power = {best_power:.2f})",
        flush=True,
    )

    return best_channel

# Ejecuta Kalibrate sobre un canal previamente seleccionado
def kal_once(band, channel, timeout_s=60) -> float | None:
    cmd = [
        "kal",
        "-b", band,
        "-c", str(channel),
        "-g", str(KAL_GAIN),
    ]

    print("\n[KAL] ejecutando:", " ".join(cmd), flush=True)

    try:
        p = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            timeout=timeout_s,
            check=False,
        )

    except subprocess.TimeoutExpired:
        print("[KAL] TIMEOUT", flush=True)
        return None

    except FileNotFoundError:
        print(
            "[KAL] ERROR: no se encontró el comando 'kal'",
            flush=True,
        )
        return None

    out = (p.stdout or "") + "\n" + (p.stderr or "")

    if p.returncode != 0:
        print(
            "[KAL] ERROR returncode:",
            p.returncode,
            flush=True,
        )
        print(out, flush=True)
        return None

    m = re.search(
        r"average absolute error.*?"
        r"([+-]?\d+(?:\.\d+)?)\s*ppm",
        out,
        flags=re.IGNORECASE,
    )

    if not m:
        print(
            "[KAL] No encontré ppm en la salida",
            flush=True,
        )
        print(out, flush=True)
        return None

    ppm = float(m.group(1))

    print(
        f"[KAL] ppm medido = {ppm:+.3f}",
        flush=True,
    )

    return ppm

# Guarda en memoria el valor obtenido por Kalibrate
def save_ppm(ppm):
    PPM_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PPM_FILE_PATH.write_text(f"{ppm:.6f}\n", encoding="utf-8")
    print(f"[PPM] Valor guardado: {ppm:+.3f} ppm", flush=True)

# Carga el valor de error del clock en PPM guardado en memoria
def load_saved_ppm():
    if not PPM_FILE_PATH.exists():
        return None

    try:
        ppm = float(PPM_FILE_PATH.read_text(encoding="utf-8").strip())
        print(f"[PPM] Valor guardado encontrado: {ppm:+.3f} ppm", flush=True)
        return ppm
    except (ValueError, OSError):
        print("[PPM] Archivo de calibración inválido. Se ignora.", flush=True)
        return None

# Interacción con el usuario antes de hacer Kalibrate
def get_default_ppm():

    respuesta = input(
        "\n¿Desea calibrar el reloj del RTL-SDR? [S/N]: "
    ).strip().upper()

    # =========================
    # SI: HACER CALIBRACIÓN
    # =========================
    if respuesta == "S":

        print(
            "\n=== CALIBRACIÓN DE RELOJ CON KALIBRATE ===",
            flush=True,
        )

        # 1. Elegir banda
        band = select_kal_band()

        # 2. Buscar canal más fuerte
        best_channel = scan_best_channel(
            band,
            timeout_s=120,
        )

        # 3. Calibrar
        if best_channel is not None:

            ppm = kal_once(
                band,
                best_channel,
                timeout_s=60,
            )

            # 4. Guardar resultado
            if ppm is not None:
                save_ppm(ppm)
                return ppm

        print(
            "[PPM] La calibración falló.",
            flush=True,
        )

    # =========================
    # NO / CALIBRACIÓN FALLIDA
    # =========================

    saved_ppm = load_saved_ppm()

    if saved_ppm is not None:
        print(
            f"[PPM] Uso último valor guardado: "
            f"{saved_ppm:+.3f} ppm",
            flush=True,
        )

        return saved_ppm

    # =========================
    # NO HAY VALOR GUARDADO
    # =========================

    print(
        f"[PPM] No hay calibración guardada. "
        f"Uso default: {DEFAULT_PPM:+.3f} ppm",
        flush=True,
    )

    return DEFAULT_PPM


# Alias
get_DEFAULT_PPM = get_default_ppm

# Redondea de manera controlada el valor en PPM para obtener un entero
def round_ppm(ppm):
    if ppm >= 0:
        return int(np.floor(ppm + 0.5))
    return int(np.ceil(ppm - 0.5))


class SpectrumAnalyzer:
    """
    Estado y operaciones del RTL-SDR.

    Este módulo no conoce Matplotlib. Se ocupa de:
    - calibración PPM;
    - apertura/cierre del SDR;
    - frecuencia central y ganancia;
    - Direct Sampling;
    - curvas de corrección;
    - adquisición IQ y Welch.
    """
    # Función de inicialización
    def __init__(self):
        self.sdr = None
        self.fs = SAMPLE_RATE_HZ

        self.current_center_hz = INITIAL_CENTER_FREQ_HZ
        self.current_gain_db = GAIN_48_DB
        self.direct_sampling_active = False

        self.current_ppm = DEFAULT_PPM

        self.freq_cal_0_mhz, self.diff_cal_0_db = load_calibration(CALIB_0_PATH)
        self.freq_cal_48_mhz, self.diff_cal_48_db = load_calibration(CALIB_48_PATH)

    # Función que define el estado del modo de operación (NORMAL/DS)
    def is_direct_sampling(self):
        return self.current_center_hz < DIRECT_SAMPLING_LIMIT_HZ

    # Función que obtiene la curva de correción correspondiente a la ganancia de operación
    def get_current_calibration(self):
        if self.current_gain_db == GAIN_0_DB:
            return self.freq_cal_0_mhz, self.diff_cal_0_db
        return self.freq_cal_48_mhz, self.diff_cal_48_db

    # Función que inicializa el dongle
    def open_sdr(self, ppm_correction: float, retries: int = 5):
        last_error = None
        applied_ppm = round_ppm(ppm_correction)

        self.current_ppm = ppm_correction

        for attempt in range(1, retries + 1):
            try:
                self.sdr = RtlSdr()
                self.sdr.sample_rate = SAMPLE_RATE_HZ

                if self.current_center_hz < DIRECT_SAMPLING_LIMIT_HZ:
                    self.sdr.set_direct_sampling(2)
                    self.direct_sampling_active = True
                else:
                    self.direct_sampling_active = False

                self.sdr.center_freq = self.current_center_hz
                self.sdr.freq_correction = applied_ppm

                try:
                    self.sdr.gain = self.current_gain_db
                except Exception as e:
                    print("[WARN] No pude setear gain:", repr(e), flush=True)

                self.fs = self.sdr.sample_rate

                print(
                    f"[PPM] Desvio medido    = {ppm_correction:+.3f} ppm\n"
                    f"[PPM] Correccion usada = {applied_ppm:+d} ppm\n"
                    f"[PPM] Error residual   = {ppm_correction - applied_ppm:+.3f} ppm",
                    flush=True,
                )

                print(
                    f"[SDR] Fc inicial = {self.current_center_hz/1e6:.4f} MHz | "
                    f"Gain = {self.sdr.gain} dB",
                    flush=True,
                )

                return self.sdr

            except Exception as e:
                last_error = e
                print(
                    f"[SDR OPEN] intento {attempt}/{retries} fallo: {repr(e)}",
                    flush=True,
                )
                time.sleep(2.0)

        raise last_error

    # Función que cierra y libera el dongle
    def close_sdr(self):
        if self.sdr is not None:
            try:
                self.sdr.close()
            except Exception:
                pass
            self.sdr = None

    # Función que activa o desactiva el direct sampling
    def update_direct_sampling(self):
        should_be_active = self.is_direct_sampling()

        if should_be_active == self.direct_sampling_active:
            return

        if should_be_active:
            self.sdr.set_direct_sampling(2)
            self.direct_sampling_active = True
            print("[SDR] Direct Sampling Q activado", flush=True)
        else:
            self.sdr.set_direct_sampling(0)
            self.direct_sampling_active = False
            print("[SDR] Direct Sampling desactivado", flush=True)

    # Función que setea Fc en el tuner del dongle
    def set_center_frequency_mhz(self, freq_mhz):
        freq_hz = float(freq_mhz) * 1e6
        freq_hz = max(MIN_FREQ_HZ, min(MAX_FREQ_HZ, freq_hz))

        self.current_center_hz = freq_hz

        try:
            self.update_direct_sampling()
            self.sdr.center_freq = self.current_center_hz

            print(
                f"[SDR] Nueva frecuencia central: "
                f"{self.current_center_hz/1e6:.4f} MHz",
                flush=True,
            )
        except Exception as e:
            print(
                "[ERROR] No pude cambiar frecuencia/modo:",
                repr(e),
                flush=True,
            )

        return self.current_center_hz / 1e6

    # Función que setea la ganancia en el dongle
    def set_gain(self, gain_db):
        self.current_gain_db = gain_db

        try:
            self.sdr.gain = self.current_gain_db

            # Se conserva el comportamiento del código original.
            self.sdr.center_freq = self.current_center_hz

            print(
                f"[GAIN] Nueva ganancia = {self.current_gain_db} dB",
                flush=True,
            )
        except Exception as e:
            print(
                "[GAIN] Error al cambiar ganancia:",
                repr(e),
                flush=True,
            )
            return False

        return True

    # Función que alterna la variable de estado de la ganancia
    def toggle_gain(self):
        if self.current_gain_db == GAIN_48_DB:
            new_gain = GAIN_0_DB
        else:
            new_gain = GAIN_48_DB

        return self.set_gain(new_gain)

    # Función que calcula el eje X (banda base a banda pasante)
    def make_freq_axis(self):
        f_rel = np.fft.fftshift(
            np.fft.fftfreq(SEG, d=1.0 / self.fs)
        )

        f_axis_hz = self.current_center_hz + f_rel

        return f_axis_hz / 1e6

    # Función que genera la curva de corrección de potencia mediante interpolación
    def make_correction_axis(self, freqs_mhz):
        if self.is_direct_sampling():
            return np.zeros_like(freqs_mhz)

        freq_cal_mhz, diff_cal_db = self.get_current_calibration()

        return np.interp(
            freqs_mhz,
            freq_cal_mhz,
            diff_cal_db,
        )

    # Función que toma muestras, preprocesa, hace FFT y Welch y postprocesa
    def acquire_spectrum(self, correction_w):
        try:
            x = self.sdr.read_samples(N)
        except Exception as e:
            print("[SDR READ ERROR]", repr(e), flush=True)
            return None

        # Eliminar transitorio.
        x = x[MUESTRAS_TRANSITORIO:]

        # Detectar saturación del ADC.
        adc_saturated = np.any(
            (np.abs(x.real) >= 1.0) |
            (np.abs(x.imag) >= 1.0)
        )

        # Corrección DC.
        x = x + IQ_DC_OFFSET * (1 + 1j)

        # Welch.
        psd_acc = np.zeros(SEG, dtype=np.float64)
        count = 0

        for start in range(0, len(x) - SEG + 1, STEP):
            chunk = x[start:start + SEG]
            xw = chunk * WIN

            X = np.fft.fft(xw, n=SEG)

            pxx = (np.abs(X) ** 2) / (WIN_POW * self.fs)
            pxx = np.fft.fftshift(pxx)

            psd_acc += pxx
            count += 1

        if count == 0:
            return None

        psd = psd_acc / count
        mag_db = 10.0 * np.log10(psd + 1e-20)

        return mag_db + correction_w, adc_saturated
