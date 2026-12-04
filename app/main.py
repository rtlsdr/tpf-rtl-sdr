import time

from operations import SpectrumAnalyzer, get_DEFAULT_PPM
from graphics import SpectrumGUI


def main():
    analyzer = SpectrumAnalyzer()

    try:
        
        # CALIBRACIÓN PPM
        current_ppm = get_DEFAULT_PPM()

        print(
            f"\n[MAIN] Corrección de frecuencia = "
            f"{current_ppm:+.3f} ppm",
            flush=True,
        )

        # Tiempo de espera para liberar el dongle despues de Kalibrate
        time.sleep(2.0)

        # ABRIR SDR
        analyzer.open_sdr(current_ppm)

        # INTERFAZ
        gui = SpectrumGUI(analyzer)
        gui.setup_plot()
        gui.full_redraw()
        gui.show()

        # LOOP PRINCIPAL
        while gui.is_open():
            result = analyzer.acquire_spectrum(
                gui.correction_w
            )

            if result is None:
                continue

            mag_db_corrected, adc_saturated = result

            gui.update_display(
                mag_db_corrected,
                adc_saturated,
            )

    except KeyboardInterrupt:
        pass

    finally:
        analyzer.close_sdr()


if __name__ == "__main__":
    main()
