"""Vista previa del visor dentro de Colab (servidor local + iframe).

    from visor_local import previsualizar
    previsualizar("visor_jarabacoa")
"""
import os, time, threading, http.server


def _servidor(carpeta):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k): super().__init__(*a, directory=carpeta, **k)
        def log_message(self, *a): pass
        def end_headers(self):
            self.send_header("Cache-Control", "no-store"); super().end_headers()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv


_PREV = {}


def previsualizar(carpeta, alto=640):
    """Vista previa interactiva en Colab. Detiene el servidor anterior y usa un puerto libre, así al cambiar de hoja siempre se ve la nueva."""
    from google.colab import output
    if _PREV.get("srv"):
        _PREV["srv"].shutdown(); _PREV["srv"].server_close()
    _PREV["srv"] = srv = _servidor(os.path.abspath(carpeta))
    print("Mostrando:", carpeta)
    output.serve_kernel_port_as_iframe(srv.server_address[1], path=f"/index.html?v={int(time.time())}", height=alto)
