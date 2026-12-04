import time

from operations import SpectrumAnalyzer
from graphics import SpectrumGUI
from startup import choose_startup_ppm


def main():
    analyzer = SpectrumAnalyzer()
    cruceta = None

    try:
        
        # La cruceta debe estar disponible ANTES de elegir la calibración.
        # Si no está conectada, el menú admite mouse o teclado.
        # El launcher usa GPIO24 para detectar la pulsación de arranque.
        # Al transferir el control al analizador puede existir una breve
        # demora hasta que el pin queda disponible. Reintentamos antes de
        # deshabilitar la cruceta para toda la sesión.
        from buttons import CrucetaGPIO
        for attempt in range(1, 11):
            try:
                cruceta = CrucetaGPIO()
            except Exception as e:
                print(f"[GPIO] Intento {attempt}/10: {e!r}", flush=True)
                if attempt < 10:
                    time.sleep(0.5)
            else:
                print("[GPIO] Cruceta activa (GPIO17/27/22/23/24)", flush=True)
                break
        if cruceta is None:
            print("[GPIO] Cruceta no disponible; se admite mouse/teclado.", flush=True)

        selection = choose_startup_ppm(cruceta)
        if selection is None:
            return

        current_ppm, did_calibrate = selection
        print(f"[MAIN] Corrección de frecuencia = {current_ppm:+.3f} ppm", flush=True)

        # Cuando se usa Kalibrate, damos tiempo a la liberación del USB.
        if did_calibrate:
            time.sleep(2.0)

        # ABRIR SDR
        analyzer.open_sdr(current_ppm)

        # INTERFAZ
        gui = SpectrumGUI(analyzer)
        gui.setup_plot()
        gui.show()  # Pantalla completa + actualización del fondo para blit.

        # LOOP PRINCIPAL: eventos GPIO en el hilo de la GUI.
        while gui.is_open():
            if cruceta is not None:
                for event in cruceta.pending(max_events=8):
                    gui.handle_navigation(event)
                    if not gui.is_open():
                        break
            if not gui.is_open():
                break
            result = analyzer.acquire_spectrum(
                gui.correction_w
            )

            if result is None:
                gui.fig.canvas.flush_events()
                continue

            mag_db_corrected, adc_saturated = result

            gui.update_display(
                mag_db_corrected,
                adc_saturated,
            )

    except KeyboardInterrupt:
        pass

    finally:
        if cruceta is not None:
            cruceta.close()
        analyzer.close_sdr()


if __name__ == "__main__":
    main()
