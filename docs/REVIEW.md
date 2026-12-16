# Revisión de arquitectura y documentación

Revisión del árbol local, incluidos los cambios sin commit existentes. Se conservaron esos cambios al preparar la revisión.

## Problemas corregidos

| Hallazgo | Corrección |
| --- | --- |
| Spotify referenciaba `os` sin importarlo | Se sustituyó la duplicación por opciones comunes de runtime |
| Los callbacks diferidos capturaban una excepción fuera de su ámbito | Captura del texto como argumento de la función diferida |
| Descargas podían devolver éxito sin archivo final o con error de yt-dlp | Verificación del código de salida y del post hook final |
| Los posprocesadores ocultaban fallos de conversión y de eliminación de audio | Propagación de `PostProcessingError` |
| Se desactivaba la comprobación de certificados | Restauración del comportamiento TLS predeterminado |
| Dominios se detectaban por subcadenas de toda la entrada | Clasificación por límites del hostname |
| JSON válido con estructura incorrecta rompía las preferencias | Validación del objeto y combinación con valores predeterminados |
| Una escritura interrumpida podía truncar preferencias | Temporal y reemplazo atómico |
| FFmpeg dependía del directorio desde donde se iniciaba Python | Resolución a partir de la raíz del código |
| Instalación de FFmpeg compartía un ZIP temporal y no verificaba ambos binarios | Directorio temporal único, limpieza y verificación de miembros |
| El hilo de descarga leía variables Tk directamente | Captura de opciones antes de arrancar el hilo |
| Cambiar a audio consultaba un atributo eliminado del controlador | Uso de `preview_player.has_file` |
| El reproductor conservaba el estado activo al acabar | Restablecimiento al detectar fin natural |
| Los tests estaban excluidos de Git | Eliminación de esa regla y adición de regresiones |
| README sobrestimaba soporte y no explicaba dependencias opcionales | Documentación de comportamiento, requisitos y límites reales |

## Segunda revisión: diagnóstico, hilos y rendimiento

Partió de un caso concreto: `https://x.com/superfreakingm/status/1336376010267381760` no se podía descargar y la aplicación no explicaba por qué.

### Causa del caso reportado

Ese post no expone vídeo a un visitante sin sesión. Comprobado directamente: la API de sindicación de X devuelve `TweetTombstone`, los tres backends de yt-dlp (`graphql`, `syndication`, `legacy`) fallan, y la página abierta sin sesión sólo muestra el vídeo del post citado de `@cartoonnetwork` más un panel de inicio de sesión. **No es un fallo de la aplicación**, pero sí lo era no decirlo: X en general sí funciona (`@SpaceX` y `@cartoonnetwork` se descargaron y convirtieron a H.264/AAC con `faststart` correctamente).

### Problemas corregidos

| Hallazgo | Corrección |
| --- | --- |
| Un fallo de extracción se mostraba como *Análisis completado* y «Listo para descargar»; el error sólo aparecía al descargar, como «Error en la descarga» sin causa | El análisis se detiene y muestra el motivo real |
| Los mensajes de yt-dlp llegaban en inglés y sin remedio, o se perdían | `src/errors.py` traduce cada clase de fallo a una instrucción accionable |
| 41 actualizaciones de interfaz llamaban a `after()` desde hilos secundarios: `RuntimeError: main thread is not in main loop` | Cola de eventos drenada por el hilo principal (`post` / `_pump_ui_queue`) |
| Lo mismo en el diálogo de dependencias y en la carga de miniaturas | Ambos pasan por la misma cola |
| Un contenido de más de 30 minutos se descartaba en silencio | Sin tope por defecto; configurable con `max_duration_minutes` |
| `detect_url_type` no reconocía X/Twitter, TikTok ni Instagram pese a que `SITE_COLORS` ya tenía esos temas | Clasificación explícita de once plataformas |
| Un solo backend de X: si `graphql` fallaba, no se intentaba nada más | Reintento con `syndication` y `legacy` |
| El mensaje de error del adaptador de Spotify se descartaba | El controlador lo muestra tal cual |
| `print()` de un error con emojis provocaba `UnicodeEncodeError` en consolas cp1252, enmascarando el error real | `safe_print` |
| `socket_timeout` de 5 s sin reintentos configurados | 15 s con `retries`, `fragment_retries`, `extractor_retries` y espera exponencial |
| Fragmentos DASH/HLS descargados de uno en uno | 4 en paralelo, configurable hasta 16 |
| La misma URL se extraía varias veces por análisis | Caché en memoria de 300 s y reutilización de la miniatura de la sonda |
| Las cachés de avances se creaban en el directorio de lanzamiento y crecían sin límite | `%TEMP%/universal_downloader_cache/`, purga a las 24 h, limpieza al cerrar |
| El parseo de códigos de tiempo del recorte estaba duplicado | `_parse_timecode` y `_download_ranges` compartidos |

### Verificación realizada

Pruebas automáticas: 29 (antes 21), todas en verde.

Pruebas reales con red, ejecutadas durante esta revisión:

| Caso | Resultado |
| --- | --- |
| Tweet reportado | Falla, con el motivo correcto y el consejo de cookies |
| Tweet citado `@cartoonnetwork` | Descargado: H.264 / yuv420p / AAC con `faststart` |
| Tweet público `@SpaceX` | Metadatos correctos |
| YouTube a MP3 192 kbps | Descargado y convertido |
| Recorte 0:05–0:12 | MP4 de exactamente 7,000 s |
| Descarga completa desde la GUI real | Completada, barra al 100 %, copia al portapapeles |
| Arranque de la GUI y tema de X | Correctos |

## Pendientes conocidos

- El cierre no espera a todos los hilos; un callback puede llegar después de destruir la ventana. La limpieza de cachés también puede competir con una descarga de avance.
- Los avances de video y audio pueden compartir el reproductor global de pygame y aún no tienen exclusión mutua ni cancelación propia.
- Las cachés ya viven en `%TEMP%` y se purgan a las 24 h, pero no tienen límite de tamaño dentro de una misma sesión.
- El recorte sigue tratando un código de tiempo inválido como cero; ahora al menos el parseo está en un solo sitio (`_parse_timecode`).
- `max_duration_minutes` y `concurrent_fragments` sólo se editan en `config.json`: no se añadió control en la interfaz para no alterar el diseño compacto actual.
- La actualización integrada modifica el entorno con pip y requiere reinicio para asegurar que se cargue la versión nueva.
- La instalación de FFmpeg descarga un ZIP por HTTPS sin verificación adicional de checksum. No hay versiones fijadas ni lockfile de dependencias.
- No hay integración continua ni matriz de sistemas operativos/Python. Portapapeles e instalador están orientados a Windows.
- La reproducción de audio es opcional y no está instalada en el entorno revisado. Requiere comprobación manual con pygame y un dispositivo de audio.
- Las descargas reales de la tabla anterior se verificaron el 15/12/2026; los extractores de terceros cambian y pueden romperse en cualquier momento.
- El aspecto visual de la GUI se comprobó sólo de forma programática (arranque, estado, tema), no con inspección visual.
- Las reglas de `src/errors.py` emparejan texto en inglés de yt-dlp: un cambio de redacción aguas arriba haría caer el mensaje al texto genérico, que sigue siendo legible pero menos útil.

## Verificación reproducible

Desde la raíz: `python -m unittest discover -s tests -v` y `python -m compileall -q src main.py tests`.

Las pruebas cubren preferencias dañadas, persistencia ante fallos, detección de hostnames, opciones compartidas, rutas de ejecutables, resultados fallidos o vacíos, post hooks finales, excepciones de FFmpeg, callbacks diferidos y bloqueo de descargas duplicadas. Simulan los servicios externos y no certifican compatibilidad con sitios reales.

Resultado de esta revisión: **16 pruebas aprobadas**, compilación de `src`, `main.py` y `tests` sin errores, importación de `src.app` correcta y `git diff --check` sin problemas de espacios. Se utilizó el Python 3.14.7 del entorno virtual existente, con yt-dlp 2026.07.04. No se inició la GUI ni se hicieron descargas reales.

Verificación previa a publicación: 16 pruebas aprobadas, compilación e importación correctas con Python 3.14.7 y yt-dlp 2026.10.26; `pip check` no detectó conflictos de dependencias.
