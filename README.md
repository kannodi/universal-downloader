# Universal Downloader

Aplicación de escritorio en Python y CustomTkinter para buscar contenido en YouTube y descargar audio o video con yt-dlp. La compatibilidad con otros sitios depende de los extractores de yt-dlp y del acceso disponible a cada recurso.

Reconoce y tematiza YouTube, Spotify, X (Twitter), TikTok, Instagram, Facebook, Reddit, Twitch, Vimeo, Dailymotion y SoundCloud; el resto de sitios pasa por el extractor genérico de yt-dlp.

## Inicio en Windows

1. Instala Python con Tkinter y activa **Add Python to PATH**.
2. Descarga o clona este repositorio.
3. Ejecuta `start.bat`. Crea `venv`, instala `requirements.txt` y abre la aplicación.
4. Si falta FFmpeg, utiliza el diálogo de dependencias para instalarlo en `bin/`, o instala FFmpeg y FFprobe en el PATH.

El instalador integrado de FFmpeg está destinado a Windows y necesita conexión a Internet. El entorno existente del proyecto utiliza Python 3.14; la compatibilidad de otras versiones depende de las dependencias instaladas. No hay una matriz de versiones certificada.

### Instalación manual y diagnóstico

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe main.py
```

Ejecuta el último comando desde la raíz del proyecto para ver los errores en consola. `start.bat` inicia la aplicación con `pythonw.exe`, que no muestra una consola.

La reproducción de avances de audio usa **pygame**, una dependencia opcional:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements-preview.txt
```

Si pygame no tiene una distribución compatible con tu versión de Python, puedes mantener las descargas sin esa función. La vista previa de video usa OpenCV y Pillow; el audio del reproductor depende de que pygame pueda abrir el archivo.

## Uso

1. Pega una URL o escribe una búsqueda y pulsa **Analizar**.
2. Si aparece una lista de resultados, selecciona el contenido.
3. Elige audio o video, formato, calidad y carpeta de destino.
4. Opcionalmente activa recorte, video sin audio o copia al portapapeles.
5. Pulsa **Descargar**. La conversión con FFmpeg puede continuar después de terminar la transferencia.

Para listas compatibles, la interfaz permite elegir un elemento o la lista completa.

> **Sin límite de duración.** Antes se descartaba en silencio todo lo que superara 30 minutos. Ahora no hay tope salvo que lo definas tú con `max_duration_minutes` en `config.json` (`0` = sin límite). El filtro nunca se aplica al flujo de Spotify.

### Contenido que exige iniciar sesión (X/Twitter, Instagram, Facebook)

Muchos posts de **X (Twitter)**, Instagram y Facebook no son visibles sin una sesión iniciada: contenido sensible, cuentas protegidas, restricción de edad o un post que sólo cita el vídeo de otro. yt-dlp responde entonces con `No video could be found in this tweet` y la descarga es imposible como invitado.

Qué hace la aplicación:

- Lo detecta durante el **análisis** y lo explica en vez de dejarte pulsar *Descargar* para que falle después.
- Reintenta automáticamente con las otras APIs de X (`syndication` y `legacy`) antes de rendirse.
- Te recuerda la opción 🍪 cuando el sitio suele exigir sesión y no tienes cookies configuradas.

Para descargarlo, elige tu navegador en el selector **🍪** (junto a las opciones de formato) y vuelve a analizar la URL: yt-dlp usará las cookies de tu sesión. Cierra el navegador por completo antes, porque Chrome bloquea su base de datos de cookies mientras está abierto. Si el vídeo pertenece a un post citado, usa directamente la URL de ese post original.

### Qué hace el soporte de Spotify

Lee metadatos de la página pública de inserción de Spotify y busca una coincidencia en YouTube. Si no encuentra el nombre, debes introducirlo manualmente. **No descarga el audio original de Spotify**. Un enlace de álbum o lista se usa para obtener texto de búsqueda; no implementa la descarga completa de todas sus canciones.

## Datos y dependencias

| Elemento | Ubicación o función |
| --- | --- |
| Preferencias | `~/.universal_downloader/config.json` |
| FFmpeg y FFprobe locales | `bin/`, junto a `main.py`; también se admite PATH |
| Avances temporales | `%TEMP%/universal_downloader_cache/` (se purga al cerrar y al arrancar lo de más de 24 h) |
| Motor de descargas | yt-dlp |
| Interfaz | CustomTkinter y Tkinter |
| Imágenes y video | Pillow y OpenCV |
| Metadatos de Spotify | requests |
| Reproducción opcional | pygame |

Las preferencias se guardan mediante un archivo temporal y sustitución atómica para reducir el riesgo de corrupción. La opción de cookies del navegador se comparte entre descargas y avances. Usa esa opción solo si el contenido requiere tu sesión.

### Ajustes avanzados en `config.json`

Estas claves no tienen control en la interfaz; edítalas con la aplicación cerrada.

| Clave | Predeterminado | Efecto |
| --- | --- | --- |
| `max_duration_minutes` | `0` | Tope de duración en minutos; `0` no limita nada |
| `concurrent_fragments` | `4` | Fragmentos DASH/HLS en paralelo (1–16). Subirlo acelera YouTube y X; bajarlo reduce el riesgo de estrangulamiento |
| `browser_cookies` | `"none"` | Navegador del que leer cookies; equivale al selector 🍪 |

## Desarrollo

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
.\venv\Scripts\python.exe -m compileall -q src main.py tests
```

Las pruebas son locales y simulan yt-dlp, errores de FFmpeg y callbacks; no descargan archivos de Internet ni sustituyen una prueba manual de la interfaz.

- [Arquitectura y decisiones](docs/ARCHITECTURE.md)
- [Revisión y limitaciones](docs/REVIEW.md)
- [Guía de contribución](CONTRIBUTING.md)

## Solución de problemas

| Síntoma | Comprobación |
| --- | --- |
| La ventana se cierra al abrir | Ejecuta `main.py` desde consola y revisa el error |
| Falla la conversión o unión | Comprueba `ffmpeg -version` y `ffprobe -version`, o reinstala los binarios locales |
| Spotify no encuentra el nombre | Introduce canción y artista manualmente; los metadatos públicos pueden cambiar |
| Un sitio rechaza el acceso | Actualiza yt-dlp desde el diálogo, comprueba la URL y, si corresponde, las cookies |
| No funciona el avance de audio | Instala pygame y comprueba que hay un dispositivo de audio disponible |
| No se genera un archivo | Comprueba el acceso al contenido y el mensaje de la barra de estado, que ya indica la causa |
| «Ese post de X no expone ningún vídeo público» | El post exige sesión o cita el vídeo de otro: elige tu navegador en 🍪, o usa la URL del post original |
| «No se pudo leer las cookies del navegador» | Ciérralo por completo (Chrome bloquea su base de datos mientras está abierto) |
| Las descargas van lentas | Sube `concurrent_fragments` en `config.json` |

## Licencia

El repositorio no incluye un archivo `LICENSE` con una licencia de software explícita. El uso previsto es educativo y personal; descarga contenido para el que tengas autorización.
