"""Convierte la carpeta de un visor en UN solo archivo .html (todo incrustado), para abrirlo con doble clic y verlo en pantalla completa.

    from html_unico import html_unico
    html_unico("visor_jarabacoa", "jarabacoa.html")

Incrusta datos.json, dem.png, topo1988.jpg, actual.jpg y las bibliotecas three.js, así que funciona sin conexión y sin servidor.
Pesa ~15-25 MB (casi todo es la imagen de la hoja).
"""
import os, re, base64, json
import httpx

_MIME = {"png": "image/png", "jpg": "image/jpeg", "json": "application/json"}


def _b64(ruta, mime):
    return f"data:{mime};base64," + base64.b64encode(open(ruta, "rb").read()).decode()


def _script(url, three_local=None):
    if three_local:                                                          # copia local de three@0.128.0 (para trabajar sin internet)
        f = os.path.join(three_local, "build/three.min.js") if "three.min.js" in url else os.path.join(three_local, url.split("three@0.128.0/")[1])
        return open(f, encoding="utf-8").read()
    r = httpx.get(url, timeout=60, follow_redirects=True); r.raise_for_status(); return r.text


def html_unico(visor, salida=None, three_local=None):
    salida = salida or os.path.basename(os.path.normpath(visor)) + ".html"
    html = open(os.path.join(visor, "index.html"), encoding="utf-8").read()
    inline = {n: _b64(os.path.join(visor, n), _MIME[n.rsplit(".", 1)[1]]) for n in ("datos.json", "dem.png", "topo1988.jpg", "actual.jpg")}
    def incrustar(m):
        return "<script>" + _script(m.group(1), three_local).replace("</script>", "<\\/script>") + "</script>"
    html = re.sub(r'<script src="([^"]+)"></script>', incrustar, html)
    cab = "<script>window.__INLINE=" + json.dumps(inline) + ";</script>\n"
    html = html.replace("<script>\n(async function", cab + "<script>\n(async function", 1)
    assert "window.__INLINE" in html and "cdn.jsdelivr" not in html and "cdnjs" not in html
    open(salida, "w", encoding="utf-8").write(html)
    print(f"Listo: {salida} ({os.path.getsize(salida) / 1e6:.1f} MB) — ábrelo con doble clic; F = pantalla completa")
    return salida
