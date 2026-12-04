#!/usr/bin/env python3
"""Un proceso corto que reserva GPIO24 hasta la primera pulsación.

Al salir este proceso, Linux libera todos sus descriptores GPIO antes
que el analizador reserve los cinco pines de la cruceta.
"""
from gpiozero import Button


def main():
    with Button(24, pull_up=True, bounce_time=0.08) as button:
        print('[BOTON] GPIO24 en espera', flush=True)
        button.wait_for_press()
        print('[BOTON] Pulsacion central recibida; soltando GPIO24', flush=True)


if __name__ == '__main__':
    main()
