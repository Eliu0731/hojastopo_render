"""Exporta el vuelo guiado del visor «terreno de papel» a MP4 nítido (cuadro a cuadro, sin saltos).

    from export_video import exportar_vuelo
    exportar_vuelo("visor_jarabacoa", "vuelo_jarabacoa")                      # 1080p, calidad alta
    exportar_vuelo("visor_jarabacoa", "vuelo_jarabacoa", calidad="borrador")  # 720p rápido, para ver el ritmo
    exportar_vuelo("visor_jarabacoa", "vuelo_jarabacoa", ancho=2560, alto=1440, supermuestreo=1.5)

Cómo se consigue la nitidez:
  · cada cuadro se captura en PNG (sin pérdida) y pasa por un tubo a ffmpeg sin recomprimir en JPEG;
  · `supermuestreo` > 1 renderiza a mayor resolución y reduce con Lanczos (bordes, rótulos y curvas más finos);
  · x264 en «slow» con CRF bajo (14 en «alta», 12 en «maxima»), color BT.709 y croma a resolución completa en la conversión.
El lugar que visita el vuelo se ilumina (lo hace el visor), así que el vídeo lo lleva ya incluido.

En CPU (Colab sin GPU) cada cuadro tarda varios segundos: la función estima el tiempo tras el primer cuadro.
Para probar usa `max_segundos=8` o `calidad="borrador"`.
"""
import os, sys, time, shutil, threading, subprocess, http.server

CALIDADES = {   # ancho, alto, fps, supermuestreo, crf, preset
    "borrador": dict(ancho=1280, alto=720, fps=24, supermuestreo=1.0, crf=20, preset="veryfast"),
    "alta": dict(ancho=1920, alto=1080, fps=24, supermuestreo=1.0, crf=14, preset="slow"),
    "maxima": dict(ancho=1920, alto=1080, fps=30, supermuestreo=1.5, crf=12, preset="slow"),
}


def _servidor(carpeta):
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k): super().__init__(*a, directory=carpeta, **k)
        def log_message(self, *a): pass
        def end_headers(self):
            self.send_header("Cache-Control", "no-store"); super().end_headers()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv


def instalar_navegador():
    """Instala Chromium para Playwright (una vez por sesión de Colab)."""
    subprocess.run([sys.executable, "-m", "playwright", "install", "--with-deps", "chromium"], check=True)


def _exportar_vuelo(visor, salida="vuelo", calidad="alta", ancho=None, alto=None, fps=None, supermuestreo=None, crf=None, preset=None,
                    picos=7, seg_por_tramo=2.1, duracion=None, max_segundos=None, dof=True, rapido=True, ui=False,
                    three_local=None, mostrar_progreso=True, print=print):
    """visor: carpeta creada por pipeline.preparar. Devuelve la ruta del MP4.
    calidad: «borrador» (720p), «alta» (1080p, por defecto) o «maxima» (1080p a 30 fps con supermuestreo 1,5); cualquier parámetro suelto manda sobre la calidad.
    picos: cuántas cumbres visita (además de la más alta y la más baja). seg_por_tramo: segundos entre puntos de la ruta (menor = vuelo más rápido).
    duracion: segundos totales (comprime o alarga el recorrido); None = ritmo natural. max_segundos: corta el vuelo (solo pruebas).
    dof: desenfoque de profundidad de campo (necesario para que las tomas macro se vean cinematográficas; el lugar enfocado sale nítido). rapido: sombras a 2048 px, calculadas una vez.
    three_local: carpeta con `npm pack three@0.128.0` descomprimido, para trabajar sin internet."""
    from playwright.sync_api import sync_playwright
    q = dict(CALIDADES[calidad])
    for k, v in dict(ancho=ancho, alto=alto, fps=fps, supermuestreo=supermuestreo, crf=crf, preset=preset).items():
        if v is not None: q[k] = v
    ancho, alto, fps, ss, crf, preset = int(q["ancho"]), int(q["alto"]), q["fps"], float(q["supermuestreo"]), q["crf"], q["preset"]
    srv = _servidor(os.path.abspath(visor))
    url = (f"http://127.0.0.1:{srv.server_address[1]}/index.html?picos={picos}&seg={seg_por_tramo}&ui={1 if ui else 0}"
           f"&rapido={1 if rapido else 0}&dof={1 if dof else 0}&dur={duracion or 0}")
    mp4 = salida if salida.lower().endswith(".mp4") else salida + ".mp4"; tmp = mp4[:-4] + "_tmp.mp4"
    vf = f"scale={ancho}:{alto}:flags=lanczos+accurate_rnd+full_chroma_int:out_color_matrix=bt709,format=yuv420p"
    ff = ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "png", "-i", "-", "-an", "-vf", vf,
          "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high", "-pix_fmt", "yuv420p",
          "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", tmp]
    t0 = time.time(); errs = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader",
                                    "--no-sandbox", "--disable-dev-shm-usage", "--force-color-profile=srgb"])
        pg = b.new_page(viewport={"width": ancho, "height": alto}, device_scale_factor=ss)
        pg.set_default_timeout(900000); pg.on("pageerror", lambda e: errs.append(str(e)))
        if three_local:
            def ruta(r):
                u = r.request.url; f = os.path.join(three_local, "build/three.min.js") if "three.min.js" in u else os.path.join(three_local, u.split("three@0.128.0/")[1])
                r.fulfill(path=f, content_type="application/javascript")
            pg.route("**/cdnjs.cloudflare.com/**", ruta); pg.route("**/cdn.jsdelivr.net/**", ruta)
        pg.goto(url); pg.wait_for_function("window.__api && window.__api.listo", timeout=300000); pg.wait_for_timeout(3000)
        total = pg.evaluate("__api.iniciar()"); dur = min(total, max_segundos) if max_segundos else total; n = max(2, int(dur * fps))
        print(f"Vuelo de {dur:.0f} s → {n} cuadros a {ancho}×{alto} ({fps} fps, supermuestreo {ss:g}×, CRF {crf})")
        por_parada = dur / (picos + 3); print(f"Ritmo: ~{por_parada:.1f} s por lugar.")
        if por_parada < 5: print(f"⚠ Ritmo muy rápido. Para un recorrido cómodo usa ≥ 6 s por lugar: duracion ≥ {6 * (picos + 3)} s (o duracion=None para el ritmo natural).")
        t1 = time.time(); pg.screenshot(type="png", timeout=900000); cal = time.time() - t1; print(f"Primer cuadro (calentamiento): {cal:.0f} s")
        t0 = time.time(); enc = subprocess.Popen(ff, stdin=subprocess.PIPE)
        try:
            for k in range(n):
                pg.evaluate("t=>__api.fijar(t)", k / fps)
                enc.stdin.write(pg.screenshot(type="png", timeout=900000))
                if mostrar_progreso and (k == 2 or k % max(1, n // 20) == 0 or k == n - 1):
                    seg = time.time() - t0; print(f"  cuadro {k + 1}/{n}  ({seg:.0f} s, faltan ~{seg / (k + 1) * (n - k - 1):.0f} s)", flush=True)
        finally:
            enc.stdin.close(); enc.wait(); b.close(); srv.shutdown()
    if errs: print("Avisos de la página:", errs[:3])
    shutil.move(tmp, mp4)
    print(f"Listo: {mp4} ({os.path.getsize(mp4) / 1e6:.1f} MB) · {time.time() - t0:.0f} s")
    return mp4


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
