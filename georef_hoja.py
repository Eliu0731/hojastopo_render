"""Georreferencia una hoja GeoPDF (LGIDict) de la serie E733 -> GeoTIFF WGS84/UTM19N recortado al marco."""
import sys, re, numpy as np, pymupdf as fitz, cv2, rasterio
from rasterio.transform import from_origin
from pyproj import Transformer, CRS
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

def leer_lgi(pdf):
    d = fitz.open(pdf); p = d[0]; o = d.xref_object(p.xref)
    nums = lambda s: [float(x) for x in re.findall(r"\(([-0-9.eE+]+)\)", s)]
    reg = [nums(m) for m in re.findall(r"\[\s*(\([^\]]*?\))\s*\]", o[o.index("/Registration"):])]
    reg = [r for r in reg if len(r) == 4]
    nl = nums(o[o.index("/Neatline"):o.index("/Projection", o.index("/Neatline"))])
    return d, p, np.array(reg), np.array(nl).reshape(-1, 2)

def datum_hoja(pdf):
    """Datum declarado en el GeoPDF: 'NAS' (NAD27, ediciones 1980s), "NAR" (NAD83≈WGS84, p. ej. Polo 1989) o "WGE" (WGS84, ediciones ~1999)."""
    d = fitz.open(pdf); o = d.xref_object(d[0].xref); i = o.index("/Projection", o.index("/Neatline"))
    m = re.search(r"/Datum\s*\((\w+)\)", o[i:]); return m.group(1) if m else "NAS"


def georef(pdf, salida, dpi=300, res=5.0):
    d, p, reg, nl = leer_lgi(pdf)
    s = dpi / 72.0; H = p.rect.height
    pix = p.get_pixmap(dpi=dpi, alpha=False)
    img = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)
    # ajuste afín px -> UTM (NAD27) por mínimos cuadrados con los 8 puntos de registro
    px = np.c_[reg[:, 0] * s, (H - reg[:, 1]) * s, np.ones(len(reg))]
    A, *_ = np.linalg.lstsq(px, reg[:, 2:4], rcond=None)           # [x,y,1] @ A = (E,N)
    res_m = np.hypot(*(px @ A - reg[:, 2:4]).T); print("residuo registro: máx %.1f m, medio %.1f m" % (res_m.max(), res_m.mean()))
    dat = datum_hoja(pdf); print("datum de la hoja:", dat)
    wgs = CRS.from_epsg(32619)
    nad27 = CRS.from_proj4("+proj=utm +zone=19 +ellps=clrk66 +towgs84=-3,142,183 +units=m +no_defs") if dat not in ("WGE", "NAR") else wgs
    T = Transformer.from_crs(wgs, nad27, always_xy=True)
    # marco (neatline) en UTM WGS84
    nlpx = np.c_[nl[:, 0] * s, (H - nl[:, 1]) * s, np.ones(len(nl))]; nlE = nlpx @ A
    Tinv = Transformer.from_crs(nad27, wgs, always_xy=True); wx, wy = Tinv.transform(nlE[:, 0], nlE[:, 1])
    x0, x1, y0, y1 = np.floor(min(wx) / res) * res, np.ceil(max(wx) / res) * res, np.floor(min(wy) / res) * res, np.ceil(max(wy) / res) * res
    w, h = int((x1 - x0) / res), int((y1 - y0) / res)
    gx, gy = np.meshgrid(x0 + (np.arange(w) + .5) * res, y1 - (np.arange(h) + .5) * res)
    ex, ny = T.transform(gx, gy)
    M = np.linalg.pinv(A[:2, :]).T                                  # (E,N) - t = [x,y] @ A[:2]  ->  [x,y] = (E,N - t) @ inv
    inv = np.linalg.inv(A[:2, :]); t = A[2, :]
    sx = (ex - t[0]) * inv[0, 0] + (ny - t[1]) * inv[1, 0]; sy = (ex - t[0]) * inv[0, 1] + (ny - t[1]) * inv[1, 1]
    out = cv2.remap(img, sx.astype(np.float32), sy.astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
    # máscara del marco
    mk = np.zeros((h, w), np.uint8); cv2.fillPoly(mk, [np.c_[(np.array(wx) - x0) / res, (y1 - np.array(wy)) / res].astype(np.int32)], 255)
    rgba = np.dstack([out, mk])
    with rasterio.open(salida, "w", driver="GTiff", width=w, height=h, count=4, dtype="uint8", crs=wgs, transform=from_origin(x0, y1, res, res), compress="deflate", photometric="RGB", alpha="YES") as dst:
        dst.write(np.moveaxis(rgba, 2, 0))
    print("ok", salida, w, h, "bbox UTM19 WGS84:", x0, y0, x1, y1)
    return (x0, y0, x1, y1)

if __name__ == "__main__":
    georef(sys.argv[1], sys.argv[2])
