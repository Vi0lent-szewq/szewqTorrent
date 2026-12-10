# ⚡ szewqTorrent

[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-4f8cff.svg)](LICENSE)
![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-7c5cff.svg)
![Portable](https://img.shields.io/badge/portable-sin%20instalar-3ddc97.svg)

Cliente BitTorrent **de código abierto y portable** para Windows, rápido y ligero.

> 🇬🇧 **English:** szewqTorrent is a fast, lightweight, open-source and portable BitTorrent client
> for Windows, built on libtorrent 2.1 and Qt 6. The interface is available in **Spanish and
> English** (Preferences → General → Language). Download `szewqTorrent.exe` from
> [Releases](../../releases); no installation needed. Usa el motor **libtorrent 2.1** (el mismo
que qBittorrent y Deluge) ajustado para descargar lo más rápido posible, con una interfaz
oscura y cómoda hecha en **Qt 6**.

![szewqTorrent](docs/captura.png)

## Funciones

- **Alta velocidad:** hasta 800 conexiones, conexión rápida a pares (200 intentos/s), cola de
  peticiones amplia, final de descarga sin modo estricto (la última parte llega antes), hilos de
  disco y de verificación según tu CPU, anuncio a todos los trackers a la vez, DHT, PEX, LSD,
  UPnP/NAT-PMP, µTP + TCP y trackers públicos extra (nunca en torrents privados).
- Archivos `.torrent` y **enlaces magnet** (también varios a la vez o info-hashes sueltos).
- Antes de descargar eliges la carpeta y **qué archivos** bajar, y ves el espacio libre.
- **Arrastrar y soltar** archivos `.torrent` o enlaces magnet sobre la ventana.
- Detecta enlaces magnet copiados en el **portapapeles**.
- Filtros (descargando, compartiendo, completados, activos, pausados, con error) y búsqueda.
- Panel de detalles: información general, archivos con **prioridades**, pares, trackers y
  **gráfica de velocidad** en tiempo real.
- Descarga **secuencial** (para ver vídeos mientras bajan), límites de velocidad globales y por
  torrent, cola con prioridades, mover archivos, verificar datos, copiar magnet.
- **Reanudación rápida:** al cerrar y abrir sigue donde se quedó, sin volver a verificar
  (se guarda cada 2 minutos y al cerrar, con escritura atómica que no se corrompe).
- Bandeja del sistema, notificación al terminar, **instancia única** (abrir un `.torrent`
  con la app ya abierta lo añade a esa misma ventana).
- Interfaz en **español o inglés** (Preferencias → General → Idioma; por defecto, el idioma
  de Windows).
- Asociación de `.torrent` y `magnet:` con un clic (Preferencias → General), sin permisos
  de administrador.

## Descargar

Ve a la sección **[Releases](../../releases)** del repositorio y descarga `szewqTorrent.exe`.
No hay que instalar nada: ponlo en una carpeta (o en un USB) y ábrelo.

## Portable

szewqTorrent es **siempre portable**. Todo se guarda junto al ejecutable:

```
szewqTorrent\
├─ szewqTorrent.exe
├─ szewqTorrent_data\   ← ajustes, reanudación, estado DHT y registro
└─ Descargas\           ← carpeta de descarga por defecto
```

- Puedes llevar la carpeta en un **USB** y usarla en cualquier PC con Windows.
- Las rutas dentro de esa carpeta se guardan como relativas, así que todo sigue funcionando
  aunque el USB cambie de letra (E:, F:, …) o muevas la carpeta.
- Si lo pones en una carpeta sin permiso de escritura (como `C:\Program Files`), usa
  `%APPDATA%\szewqTorrent` automáticamente.
- En *Acerca de* verás el modo activo y un botón para abrir la carpeta de datos.

## Compilar `szewqTorrent.exe` tú mismo

### Opción A: compilar en tu PC (lo más fácil)

1. Instala **Python 3.12 (64 bits)** desde <https://www.python.org/downloads/windows/>
   (marca *"Add python.exe to PATH"*).
2. Haz doble clic en **`build_windows.bat`**.
3. Cuando termine tendrás **`dist\szewqTorrent.exe`**: un solo archivo, no hace falta instalar
   nada más. Cópialo donde quieras.

### Opción B: GitHub Actions

Sube esta carpeta a un repositorio de GitHub. El flujo `.github/workflows/build-windows.yml`
ejecuta las pruebas, compila el `.exe`, lo autoprueba y lo deja en la pestaña **Actions**
(artefacto `szewqTorrent-windows`). Cada subida a `main` publica además la *release*
`vX.Y.Z` con la versión de `szewqtorrent/__init__.py` (para sacar una versión nueva, sube ese número).

### Ejecutar sin compilar

Doble clic en `run_from_source.bat` (instala las dependencias la primera vez).

## Consejos para máxima velocidad

- La primera vez que lo abras, **permite el acceso en el Firewall de Windows** (redes
  privadas y públicas); si no, nadie podrá conectarse a ti y la velocidad baja mucho.
- Deja **UPnP / NAT-PMP** activados, o abre en tu router el puerto que aparece abajo en la
  barra de estado.
- No pongas límite de subida muy bajo: BitTorrent premia a quien comparte (por debajo de
  ~20 % de tu subida máxima, la bajada se resiente).
- Con muchos torrents a la vez, sube "Descargas activas a la vez" en Preferencias → Velocidad.


## Desarrollo

```bash
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python -m pytest -q tests
python -m szewqtorrent
```

Estructura:

| Archivo | Qué hace |
|---|---|
| `szewqtorrent/engine.py` | Motor: sesión libtorrent, ajustes de velocidad, alertas, reanudación |
| `szewqtorrent/models.py` | Modelo de la tabla (actualizaciones incrementales) y filtros |
| `szewqtorrent/ui/main_window.py` | Ventana principal, barra, bandeja, arrastrar y soltar |
| `szewqtorrent/ui/details.py` | Pestañas de detalles |
| `szewqtorrent/ui/dialogs.py` | Añadir torrent/magnet, preferencias, límites, eliminar |
| `szewqtorrent/ui/theme.py` | Tema oscuro e iconos vectoriales |
| `szewqtorrent/paths.py` | Modo portable y rutas relativas a la app |
| `szewqtorrent/i18n.py`, `i18n_en.py` | Idiomas: textos en español en el código y traducción inglesa |
| `szewqtorrent/__main__.py` | Arranque, instancia única, `--selftest` |

## Contribuir y licencia

Las contribuciones son bienvenidas: lee [CONTRIBUTING.md](CONTRIBUTING.md).

Para añadir o cambiar textos: escríbelos en español envueltos en `tr("...")` y añade su
traducción en `szewqtorrent/i18n_en.py`. Las pruebas fallan si falta alguna traducción.

szewqTorrent es software libre bajo licencia **[MIT](LICENSE)**. Los componentes de terceros
que incluye el ejecutable (libtorrent, Qt/PySide6, Python…) tienen sus propias licencias:
consulta [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Usa szewqTorrent solo para contenido que tengas derecho a descargar y compartir.
