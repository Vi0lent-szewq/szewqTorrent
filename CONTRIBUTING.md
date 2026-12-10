# Cómo contribuir

¡Gracias por querer ayudar!

1. Haz un *fork* y crea una rama para tu cambio.
2. Instala las dependencias de desarrollo: `pip install -r requirements-dev.txt`
3. Ejecuta las pruebas antes de enviar tu *pull request*:
   ```bash
   QT_QPA_PLATFORM=offscreen python -m pytest -q tests
   ```
   (En Windows/PowerShell: `$env:QT_QPA_PLATFORM="offscreen"; python -m pytest -q tests`)
4. Si añades textos visibles, escríbelos en español con `tr("...")` y añade la traducción
   inglesa en `szewqtorrent/i18n_en.py`.
5. Describe en el *pull request* qué cambia y cómo lo probaste.

Para reportar un error, abre un *issue* indicando la versión de Windows, los pasos para
reproducirlo y, si puedes, el archivo `szewqTorrent_data\szewqTorrent.log`.
