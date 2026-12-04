"""Configuración de pantalla completa para ventanas Matplotlib.

En Raspberry Pi OS, Matplotlib normalmente utiliza un backend Qt.
Si el backend no ofrece full-screen se conserva la ventana normal.
"""


def show_fullscreen(fig):
    """Mostrar ventana a pantalla completa; no oculta el contenido de la figura."""
    manager = getattr(fig.canvas, "manager", None)
    if manager is None:
        return False

    window = getattr(manager, "window", None)
    if window is not None and hasattr(window, "showFullScreen"):
        window.showFullScreen()
        return True

    # Respaldo para backends con API de fullscreen sin ventana Qt.
    if hasattr(manager, "full_screen_toggle"):
        try:
            manager.full_screen_toggle()
            return True
        except (NotImplementedError, AttributeError):
            pass
    return False
