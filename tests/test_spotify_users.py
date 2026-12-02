"""Encontrar un perfil de Spotify por el nombre visible, sin cuenta."""

import unittest
from unittest import mock

from BeatShell.sources import spotify
from BeatShell.sources.spotify import NotFound, Profile, SpotifyError, find_users, username_guesses


class Guesses(unittest.TestCase):
    def test_name_with_spaces_and_accents(self):
        got = username_guesses("  Aldán  Lema ")
        for want in ("aldánlema", "aldán.lema", "aldan_lema", "aldanlema"):
            self.assertIn(want, username_guesses("  Aldán  Lema ", limit=99))
        self.assertLessEqual(len(got), 10)
        self.assertEqual(len(got), len(set(got)))

    def test_username_goes_first_and_alone(self):
        self.assertEqual(username_guesses("@Pepe.Perez"), ["pepe.perez"])

    def test_nothing_to_try(self):
        for bad in ("", " ", "@", "a", "https://x.com/y", None):
            self.assertEqual(username_guesses(bad), [], bad)


class Find(unittest.TestCase):
    def find(self, name, pages):
        def page(uid):
            r = pages.get(uid, NotFound("404"))
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(spotify, "_profile_page", side_effect=page):
            return [p.id for p in find_users(name)]

    def test_order(self):
        def prof(uid, name, n):
            return Profile(id=uid, name=name, playlists=[(f"playlist:{i}", "x") for i in range(n)])
        pages = {"aldanlema": prof("aldanlema", "Otro", 0), "aldan.lema": prof("aldan.lema", "A. L.", 3),
                 "aldan-lema": prof("aldan-lema", "Aldan Lema", 1)}
        self.assertEqual(self.find("Aldan Lema", pages), ["aldan-lema", "aldan.lema", "aldanlema"])

    def test_nobody(self):
        self.assertEqual(self.find("Nadie Conocido", {}), [])

    def test_network_problems_are_not_nobody(self):
        with self.assertRaisesRegex(SpotifyError, "conectar"):
            self.find("ana", {"ana": SpotifyError("No se pudo conectar")})


if __name__ == "__main__":
    unittest.main()
