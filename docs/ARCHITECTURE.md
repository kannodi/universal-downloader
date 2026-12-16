# Arquitectura

## Organización y responsabilidades

| Módulo | Responsabilidad |
| --- | --- |
| `main.py` | Entrada; invoca la función principal de la aplicación |
| `src/app.py` | Construcción de ventana, ensamblaje de componentes y diálogo de dependencias |
| `src/gui/components/` | Controles, selección de formatos, resultados y reproductor de video |
| `src/gui/controller.py` | Coordina análisis, descargas, avances y actualizaciones de interfaz |
| `src/video_downloader.py` | Metadatos, búsquedas, descargas y posprocesadores FFmpeg |
| `src/spotify_downloader.py` | Metadatos públicos de Spotify y búsqueda de audio en YouTube |
| `src/runtime.py` | Localización de ejecutables y opciones comunes de yt-dlp |
| `src/urls.py` | Clasificación de entrada sin depender de GUI ni del motor de descarga |
| `src/errors.py` | Traduce los fallos de yt-dlp a instrucciones accionables en español |
| `src/config.py` | Preferencias JSON y escritura atómica |
| `src/dependency_checker.py` | Verificación, instalación local de FFmpeg y actualización de yt-dlp |
| `src/gui/preview_manager.py` | Estado y operaciones de reproducción de audio |
| `src/gui/clipboard_manager.py` | Copia de archivos mediante PowerShell en Windows |

```mermaid
flowchart TD
    UI["Ventana y componentes"] --> C["Controlador"]
    C --> V["Descargador de video y audio"]
    C --> S["Adaptador Spotify"]
    C --> P["Reproducción y portapapeles"]
    V --> R["Opciones y ejecutables"]
    S --> R
    R --> CFG["Preferencias JSON"]
```

## Flujo de una descarga

El controlador lee formato, calidad, carpeta, recorte y opciones desde los widgets antes de iniciar el hilo de descarga. El hilo selecciona el adaptador y ejecuta yt-dlp; los hooks publican progreso mediante `ui.post`, que encola la llamada para el hilo principal. La finalización de la transferencia no implica que termine la conversión. El resultado positivo requiere un código de salida cero y al menos una ruta final comunicada por el post hook.

Para una lista, el resultado representa el trabajo conjunto: un error puede dejar elementos ya descargados. El controlador bloquea nuevos análisis y descargas mientras una descarga está activa. La cancelación se consulta desde los hooks de progreso; no interrumpe inmediatamente un proceso FFmpeg que ya esté convirtiendo.

## Cola de eventos de interfaz

Tkinter no es seguro para hilos: `widget.after()` registra un comando de Tcl y, llamado desde un hilo secundario, puede fallar con `RuntimeError: main thread is not in main loop` o dejar la ventana en un estado inconsistente. El código antiguo lo hacía en las 41 actualizaciones de interfaz del controlador, en el diálogo de dependencias y en la carga de miniaturas.

Ahora la ventana expone `post(callback)`:

- Desde el hilo principal ejecuta el callback en el acto.
- Desde cualquier otro hilo lo pone en una `queue.Queue`.
- `_pump_ui_queue` la vacía cada 40 ms con un `after` creado **en el hilo principal**, y se cancela al cerrar.

Ningún hilo de trabajo vuelve a tocar `after`; hay una prueba de regresión que lo comprueba (`ui.after.assert_not_called()`).

## Diagnóstico de fallos de extracción

`get_video_info` y `get_playlist_info` devolvían `None` ante cualquier fallo y el controlador lo interpretaba como «contenido detectado, listo para descargar». El usuario veía *Análisis completado*, pulsaba *Descargar* y sólo recibía *Error en la descarga*, sin causa ni remedio.

Ahora cada fallo pasa por `src/errors.py`:

- `friendly_error` empareja el texto de yt-dlp con una regla y devuelve qué hacer (elegir cookies, revisar la URL, instalar FFmpeg, liberar disco...).
- Los descargadores guardan el resultado en `last_error`; el controlador lo muestra y **aborta el análisis** en vez de declararlo correcto.
- `_with_cookie_hint` añade el consejo de 🍪 sólo en sitios que suelen exigir sesión y cuando no hay cookies configuradas.
- `safe_print` evita que un `UnicodeEncodeError` al imprimir emojis en una consola cp1252 enmascare el error real.

Cuando un sitio ofrece varias APIs, `_retry_options` define los reintentos: para X se prueba `syndication` y luego `legacy`. Se informa del **primer** fallo, no del último, porque las APIs de reserva responden 404 genéricos que no explican nada. Una cancelación del usuario se vuelve a lanzar sin tocar y sin reintentos, para que la interfaz pueda distinguirla de un error.

## Rendimiento

| Cambio | Motivo |
| --- | --- |
| `concurrent_fragment_downloads` (4 por defecto, configurable 1–16) | yt-dlp pedía los fragmentos DASH/HLS de uno en uno: era el cuello de botella real en YouTube y X |
| `http_chunk_size` de 10 MiB | Reduce el estrangulamiento del CDN de YouTube |
| `socket_timeout` de 5 s a 15 s, más `retries`, `fragment_retries`, `extractor_retries` y espera exponencial | Con 5 s cualquier CDN lento provocaba un fallo que parecía definitivo |
| Caché de metadatos en memoria (300 s, máx. 64 entradas) | La interfaz extraía la misma URL varias veces por análisis (sonda de lista, miniatura, formatos) |
| Reutilizar la miniatura de la sonda de lista | Elimina una segunda extracción completa por cada vídeo analizado |
| Avances en `%TEMP%/universal_downloader_cache/`, purgados a las 24 h | Antes se creaban carpetas ocultas junto al directorio de lanzamiento y crecían sin límite |

## Decisiones de esta revisión

- Mantener los módulos y firmas públicas para preservar los cambios locales existentes.
- Compartir opciones de cookies y FFmpeg en `runtime.py`, incluso para los avances.
- Resolver `bin/` desde `__file__`, independientemente del directorio de ejecución.
- Clasificar sitios por hostname: un dominio en el texto de una búsqueda, una ruta o los parámetros no identifica una plataforma.
- Mantener habilitada la validación TLS predeterminada de yt-dlp.
- Propagar los errores de los posprocesadores obligatorios; no presentar una conversión fallida como exitosa.
- Guardar preferencias en un temporal del mismo directorio y reemplazar el JSON al terminar. Un bloqueo protege las escrituras de una misma instancia; no coordina procesos distintos.
- Usar `unittest` para regresiones sin añadir dependencias de desarrollo.
- Sin tope de duración por defecto: el antiguo límite de 30 minutos rechazaba contenido legítimo sin avisar. Queda como `max_duration_minutes` en las preferencias.
- Clasificar explícitamente X/Twitter, TikTok, Instagram, Facebook, Reddit, Twitch, Vimeo, Dailymotion y SoundCloud. `SITE_COLORS` ya definía varios de esos temas, pero `detect_url_type` nunca devolvía sus claves.
- Reportar el mensaje que devuelve el adaptador de Spotify: el controlador lo descartaba y mostraba un error genérico.
- Centralizar el parseo de códigos de tiempo del recorte, antes duplicado en vídeo y audio.

## Límites de separación

El controlador sigue conociendo widgets concretos y algunos métodos privados de la ventana. No es una implementación estricta de MVC ni una capa de servicios independiente. La aplicación también conserva un singleton de configuración para compatibilidad; `Config` acepta un directorio alternativo para probar persistencia sin tocar preferencias reales.

La cola de eventos de interfaz ya existe (`post` / `_pump_ui_queue`). Una evolución posterior puede introducir una solicitud de descarga inmutable y un servicio de trabajos cancelables. Debe acompañarse de pruebas de cierre de ventana, operaciones simultáneas y uso de la interfaz real antes de reemplazar el controlador actual.
