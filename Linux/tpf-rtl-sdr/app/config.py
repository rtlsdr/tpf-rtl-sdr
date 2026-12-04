from pathlib import Path
import numpy as np

# =========================
# KALIBRATE
# =========================
KAL_BANDS = {
    "1": "GSM850",
    "2": "GSM900",
    "3": "EGSM",
    "4": "DCS",
    "5": "PCS",
}
KAL_GAIN = 49

# =========================
# RTL-SDR
# =========================
MIN_FREQ_HZ = 0.5e6
MAX_FREQ_HZ = 1766e6
DIRECT_SAMPLING_LIMIT_HZ = 25e6

INITIAL_CENTER_FREQ_HZ = 102.3e6
SAMPLE_RATE_HZ = 2.4e6
GAIN_0_DB = 0
GAIN_48_DB = 48
DEFAULT_PPM = 2

# =========================
# FFT Y WELCH
# =========================
SEG = 1024
OVERLAP = 0.25
STEP = int(SEG * (1 - OVERLAP))
WIN = np.hamming(SEG)
WIN_POW = (WIN**2).sum()
N = 32768

# =========================
# CORRECCIONES
# =========================
IQ_DC_OFFSET = 7.9e-4
MUESTRAS_TRANSITORIO = 2000

# =========================
# GRÁFICO
# =========================
Y_MIN_INIT = -150
Y_MAX_INIT = -30
FREQ_STEP_MHZ_INIT = 0.1

# =========================
# RUTAS
# =========================
# Ruta independiente de Docker, Windows y directorio actual de ejecucion.
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_DIR / "data"
PEAK_CSV_PATH = DATA_DIR / "peak_log.csv"
CALIB_0_PATH = DATA_DIR / "corr0dB.csv"
CALIB_48_PATH = DATA_DIR / "corr48dB.csv"
PPM_FILE_PATH = DATA_DIR / "ppm_calibration.txt"
