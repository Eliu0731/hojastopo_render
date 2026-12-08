# Terreno de papel: cualquier hoja topo 1:50 000 → 3D interactivo
Funciona con las **121 hojas** de la República Dominicana (serie E733, NIMA/DMA) de la Biblioteca PCL (Universidad de Texas), o con otro GeoPDF tuyo.

![Jarabacoa](docs/vista_jarabacoa.png)

## En Google Colab
[![Abrir en Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Eliu0731/hojastopo_render/blob/main/terreno_papel_colab.ipynb)

Abre el notebook con el botón, cambia `HOJA` y ejecuta de arriba abajo. El propio notebook descarga el código de este repositorio (no hay que subir ningún zip).

## Qué hace cada archivo
- `pipeline.py` → `preparar(hoja)`: descarga y georreferencia la hoja (GeoPDF/LGIDict, NAD27→WGS84), recorta el marco, baja el relieve (GEM-15 de Google, 15 m, CC BY 4.0; si no responde, AWS Terrarium),
  crea la imagen «actual» (tinte por altura + sombras + curvas), elige cumbres con GeoNames, trae **pueblos y ríos principales** (OpenStreetMap vía Overpass + GeoNames) y escribe la carpeta del visor.
- `plantilla/index.html` → visor three.js (control de edición 1988↔actual, color por altura, relieve, notas con nombre y altura, ríos dibujados sobre el relieve, pueblos, botones Cumbres/Pueblos/Ríos, vuelo guiado).
- Visor: **reproductor** inferior (▶/❚❚, inicio, línea de tiempo con un punto por lugar, velocidad 0,5×–2×), controles laterales (brújula, **2D/3D**, zoom +/−) y un vuelo que en cada lugar hace una toma amplia y una **macro** con profundidad de campo. Con `res_dem=15` (en `preparar` o `RES_DEM` en el cuaderno) se usan los 15 m completos de GEM-15, más fino pero con malla 4× más pesada.
- `export_video.py` → `exportar_vuelo(visor, salida, calidad="alta")`: graba el **Vuelo guiado** a **MP4 nítido** (Chromium sin pantalla + ffmpeg): cuadros PNG sin pérdida, 1080p, x264 `slow` con CRF 14, BT.709; `calidad="maxima"` sube a 30 fps con supermuestreo 1,5× y `"borrador"` hace 720p rápido para ver el ritmo. Cada lugar que visita el vuelo se **ilumina**. Render en CPU: unos 2-4 s por cuadro (prueba con `max_segundos=8`).
- `visor_local.py` → `previsualizar(visor)`: vista previa del visor dentro de Colab.
- `html_unico.py` → `html_unico(visor)`: convierte el visor en UN solo `.html` (datos, imágenes y three.js incrustados) que se abre con doble clic, sin conexión, con botón/tecla F de pantalla completa.
- En el visor, la barra de controles se oculta con **▾ Ocultar** (o la tecla **H**) y vuelve con **▴ Controles**.
- `gem15.py` → celdas y URLs del DTM GEM-15 en el bucket público de Google (se lee solo la ventana de la hoja; por defecto se promedia a 30 m para que el visor no pese; `res_dem=15` da la resolución completa pero 4 veces más vértices).
- `catalogo_utexas.py`, `georef_hoja.py`: catálogo de hojas y georreferenciación.

## Notas
- Las alturas de las cumbres vienen del modelo de elevación (GEM-15, ortométricas EGM96; con `fuente_dem="terrarium"`, SRTM); la hoja impresa puede traer cotas distintas. Para fijar nombre/altura leídos de la hoja usa `EXTRAS` (con `"s": "hoja"`).
- Las hojas llevan la leyenda *Limited distribution*: verifica los términos antes de publicar.
- `correcciones_hojas.json`: lo verificado en la hoja impresa por hoja (cotas, cumbres, pueblos que sí figuran, nombres). Se aplica solo al elegir esa hoja.
