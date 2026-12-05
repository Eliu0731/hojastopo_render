"""Graba el vuelo guiado del visor «terreno de papel» a MP4 y/o GIF (cuadro a cuadro, sin saltos).

    from export_video import exportar_vuelo
    exportar_vuelo("visor_jarabacoa", "vuelo_jarabacoa", formatos=("mp4", "gif"), ancho=1280, alto=720, fps=24)

Abre la página en Chromium sin pantalla (Playwright), fija el tiempo del vuelo, captura cada cuadro y lo manda a ffmpeg.
En CPU (Colab sin GPU) cada cuadro tarda unos segundos: para probar usa `picos=1, seg_por_tramo=1.2, fps=12`.
"""
import os, sys, time, shutil, threading, functools, subprocess, http.server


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


def instalar_navegador():
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True)


def _exportar_vuelo(visor, salida="vuelo", formatos=("mp4",), ancho=1280, alto=720, fps=24, picos=7, seg_por_tramo=2.1, max_segundos=None, duracion=None,
                   gif_ancho=640, gif_fps=12, crf=20, ui=False, rapido=True, dof=True, three_local=None, mostrar_progreso=True, print=print):
    """visor: carpeta creada por pipeline.preparar. Devuelve la lista de archivos generados.
    picos: cuántas cumbres visita (además de la más alta y la más baja). seg_por_tramo: segundos entre puntos de la ruta (menor = vuelo más rápido).
    duracion: segundos totales del vuelo completo (recorre todas las cumbres comprimiendo el tiempo; None = natural, ~2 s por tramo). max_segundos: corta el vuelo (solo para pruebas técnicas). rapido: sombras a 2048 px (más veloz, casi igual). dof: desenfoque de profundidad de campo. three_local: carpeta con `npm pack three@0.128.0` descomprimido, para trabajar sin internet."""
    from playwright.sync_api import sync_playwright
    srv = _servidor(os.path.abspath(visor)); url = f"http://127.0.0.1:{srv.server_address[1]}/index.html?picos={picos}&seg={seg_por_tramo}&ui={1 if ui else 0}&rapido={1 if rapido else 0}&dof={1 if dof else 0}&dur={duracion or 0}"
    mp4 = salida + ".mp4"; tmp = salida + "_tmp.mp4"
    ff = ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-", "-an",
          "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp]
    t0 = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader", "--no-sandbox", "--disable-dev-shm-usage"])
        pg = b.new_page(viewport={"width": ancho, "height": alto}, device_scale_factor=1)
        pg.set_default_timeout(600000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        if three_local:
            def ruta(r):
                u = r.request.url; f = os.path.join(three_local, "build/three.min.js") if "three.min.js" in u else os.path.join(three_local, u.split("three@0.128.0/")[1])
                r.fulfill(path=f, content_type="application/javascript")
            pg.route("**/cdnjs.cloudflare.com/**", ruta); pg.route("**/cdn.jsdelivr.net/**", ruta)
        pg.goto(url); pg.wait_for_function("window.__api && window.__api.listo", timeout=180000); pg.wait_for_timeout(3000)
        total = pg.evaluate("__api.iniciar()"); dur = min(total, max_segundos) if max_segundos else total; n = max(2, int(dur * fps))
        print(f"Vuelo de {dur:.0f} s → {n} cuadros a {ancho}×{alto}")
        por_parada = dur / (picos + 3); print(f"Ritmo: ~{por_parada:.1f} s por cumbre.")
        if por_parada < 5: print(f"⚠ Ritmo muy rápido. Para un recorrido cómodo usa ≥ 6 s por cumbre: DURACION ≥ {6 * (picos + 3)} s (o DURACION = 0 para el ritmo natural, ~{(picos + 3) * 3 * seg_por_tramo:.0f} s con SEG = {seg_por_tramo}).")
        t1 = time.time(); pg.screenshot(type="jpeg", quality=50, timeout=600000); print(f"Primer cuadro (calentamiento): {time.time() - t1:.0f} s"); t0 = time.time(); enc = subprocess.Popen(ff, stdin=subprocess.PIPE)
        try:
            for k in range(n):
                pg.evaluate("t=>__api.fijar(t)", k / fps)
                enc.stdin.write(pg.screenshot(type="jpeg", quality=95, timeout=600000))
                if mostrar_progreso and (k % max(1, n // 20) == 0 or k == n - 1):
                    seg = time.time() - t0; print(f"  cuadro {k + 1}/{n}  ({seg:.0f} s, faltan ~{seg / (k + 1) * (n - k - 1):.0f} s)", flush=True)
        finally:
            enc.stdin.close(); enc.wait(); b.close(); srv.shutdown()
    if errs: print("Avisos de la página:", errs[:3])
    out = []
    if "mp4" in formatos: shutil.move(tmp, mp4); out.append(mp4)
    if "gif" in formatos:
        src = mp4 if "mp4" in formatos else tmp; gif = salida + ".gif"
        vf = f"fps={gif_fps},scale={gif_ancho}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=192:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vf", vf, "-loop", "0", gif], check=True); out.append(gif)
        if "mp4" not in formatos: os.remove(tmp)
    print("Listo:", ", ".join(f"{o} ({os.path.getsize(o) / 1e6:.1f} MB)" for o in out), f"· {time.time() - t0:.0f} s")
    return out


def exportar_vuelo(*args, **kwargs):
    """Igual que _exportar_vuelo; funciona también dentro de Jupyter/Colab (que ya tiene un bucle asyncio) ejecutando Playwright en un hilo aparte."""
    import asyncio, queue, concurrent.futures
    try: asyncio.get_running_loop()
    except RuntimeError: return _exportar_vuelo(*args, **kwargs)
    q = queue.Queue(); kwargs["print"] = lambda *a, **k: q.put(" ".join(str(x) for x in a))
    with concurrent.futures.ThreadPoolExecutor(1) as ex:
        fut = ex.submit(_exportar_vuelo, *args, **kwargs)
        while not fut.done() or not q.empty():
            try: print(q.get(timeout=0.3), flush=True)
            except queue.Empty: pass
        return fut.result()
