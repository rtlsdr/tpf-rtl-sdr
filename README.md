# Analizador de Espectro RTL-SDR con Docker

Este proyecto ejecuta un analizador de espectro basado en RTL-SDR dentro de un entorno Linux reproducible usando Docker.

El sistema permite:

- adquirir muestras I/Q desde un dongle RTL-SDR;
- procesar el espectro mediante FFT/Welch;
- aplicar correcciones para mitigar efectos del hardware;
- visualizar el espectro en tiempo real;
- ejecutar herramientas Linux como `rtl_test` y `kalibrate-rtl`;
- guardar logs y mediciones en la carpeta `data/`.

El programa corre dentro de Docker sobre Linux/WSL2. En Windows, el RTL-SDR se pasa a WSL2 mediante `usbipd-win`.

El paso a paso para la instalación y utilización del hardware se encuentra en el documento MANUAL_windows. (También existe una versión en Linux en su correspondiente carpeta del repositorio)