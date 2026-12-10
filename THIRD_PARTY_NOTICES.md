# Componentes de terceros

El código de szewqTorrent está bajo licencia [MIT](LICENSE). El ejecutable para Windows
(`szewqTorrent.exe`) incluye además estos componentes, cada uno con su propia licencia:

| Componente | Licencia | Web |
|---|---|---|
| libtorrent (rasterbar) 2.1 | BSD 3-Clause | <https://libtorrent.org> |
| Qt 6 / PySide6 (Qt for Python) | LGPL-3.0 | <https://www.qt.io/qt-for-python> |
| Python 3 | PSF License | <https://www.python.org> |
| OpenSSL (enlazado dentro de libtorrent) | Apache-2.0 | <https://www.openssl.org> |
| Boost (enlazado dentro de libtorrent) | Boost Software License 1.0 | <https://www.boost.org> |
| PyInstaller (cargador del .exe) | GPL-2.0 con excepción para ejecutables generados | <https://pyinstaller.org> |
| Microsoft Visual C++ Runtime | Licencia redistribuible de Microsoft | <https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist> |

## Sobre Qt y la LGPL-3.0

szewqTorrent usa Qt/PySide6 **sin modificar**, como bibliotecas dinámicas. Conforme a la
LGPL-3.0, puedes sustituir Qt/PySide6 por otra versión compatible: el código fuente completo
de szewqTorrent está en este repositorio y `build_windows.bat` reconstruye el ejecutable con las
versiones de PySide6 que tú instales (cámbialas en `requirements.txt`). El código fuente de Qt y
PySide6 está disponible en <https://code.qt.io>.
