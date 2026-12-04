"""Prueba independiente de la cruceta de cinco pulsadores."""
from signal import pause
from gpiozero import Button

PINES = {"ARRIBA": 17, "ABAJO": 27, "IZQUIERDA": 22, "DERECHA": 23, "CENTRO": 24}
botones = []
try:
    for nombre, pin in PINES.items():
        boton = Button(pin, pull_up=True, bounce_time=0.05)
        boton.when_pressed = lambda n=nombre: print(f"{n} PRESIONADO", flush=True)
        boton.when_released = lambda n=nombre: print(f"{n} LIBERADO", flush=True)
        botones.append(boton)
    print("Cruceta lista. Presioná botones. Ctrl+C para terminar.")
    pause()
except KeyboardInterrupt:
    print("Finalizando prueba...")
finally:
    for boton in botones:
        boton.close()
