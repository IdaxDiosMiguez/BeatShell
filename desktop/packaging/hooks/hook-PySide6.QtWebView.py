"""PyInstaller no conoce PySide6.QtWebView: se lleva su módulo de Qt y el visor del sistema.

Solo el plugin «native» (WebKit en macOS, WebView2 en Windows): el de WebEngine necesitaría
meter un navegador entero en la app.
"""

from PyInstaller.utils.hooks.qt import add_qt6_dependencies, pyside6_library_info

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
binaries += [b for b in pyside6_library_info.collect_plugins("webview") if "webengine" not in b[0].lower()]
