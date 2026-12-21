"""El icono de la app con el color elegido, fuera de la app (macOS)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from beatshell_desktop import mac_icon


class _Pixmap:  # sin crear una QApplication: la de las otras pruebas tiene que ser la única
    def save(self, path, _fmt):
        Path(path).write_bytes(b"png")
        return True


class MacIcon(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = Path(self.tmp.name) / "BeatShell.app"
        self.app.mkdir()
        p = mock.patch.object(mac_icon, "bundle", return_value=self.app)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.custom = False  # «Icon\r» no se puede crear en Windows: se simula
        mock.patch.object(mac_icon, "has_custom", lambda _app: self.custom).start()
        self.run_ = mock.patch.object(mac_icon.subprocess, "Popen").start()
        mock.patch.object(mac_icon.logo, "pixmap", return_value=_Pixmap()).start()
        mock.patch.object(mac_icon, "CACHE_DIR", Path(self.tmp.name) / "cache").start()
        self.addCleanup(mock.patch.stopall)

    def png(self):
        return self.run_.call_args.args[0][-1]

    def test_sets_the_chosen_colour(self):
        mac_icon.apply("neon")
        self.assertTrue(Path(self.png()).is_file())

    def test_default_colour_removes_it_only_if_there_is_one(self):
        mac_icon.apply(mac_icon.DEFAULT_PALETTE)
        self.run_.assert_not_called()
        self.custom = True
        mac_icon.apply(mac_icon.DEFAULT_PALETTE)
        self.assertEqual(self.png(), "")

    def test_on_start_only_if_missing(self):
        self.custom = True
        mac_icon.apply("neon", changed=False)
        self.run_.assert_not_called()
        self.custom = False  # un .app nuevo, de una actualización
        mac_icon.apply("neon", changed=False)
        self.run_.assert_called_once()

    def test_nothing_outside_the_packaged_mac_app(self):
        with mock.patch.object(mac_icon, "bundle", return_value=None):
            mac_icon.apply("neon")
        self.run_.assert_not_called()


if __name__ == "__main__":
    unittest.main()
