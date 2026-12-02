"""Encontrar un perfil de Spotify por el nombre visible, sin cuenta."""

import unittest
from unittest import mock

from BeatShell.sources import spotify
from BeatShell.sources.spotify import NotFound, Profile, SpotifyError, find_users, username_guesses


class Guesses(unittest.TestCase):
    def test_name_with_spaces_and_accents(self):
        got = username_guesses("  Lóla  Marin ")
        for want in ("lólamarin", "lóla.marin", "lola_marin", "lolamarin"):
            self.assertIn(want, username_guesses("  Lóla  Marin ", limit=99))
        self.assertLessEqual(len(got), 10)
        self.assertEqual(len(got), len(set(got)))

    def test_username_goes_first_and_alone(self):
        self.assertEqual(username_guesses("@Pepe.Perez"), ["pepe.perez"])

    def test_nothing_to_try(self):
        for bad in ("", " ", "@", "a", "https://x.com/y", None):
            self.assertEqual(username_guesses(bad), [], bad)


class Find(unittest.TestCase):
    def find(self, name, pages, known=None):
        def page(uid):
            r = pages.get(uid, NotFound("404"))
            if isinstance(r, Exception):
                raise r
            return r
        with mock.patch.object(spotify, "_profile_page", side_effect=page):
            return [p.id for p in find_users(name, known)]

    def test_order(self):
        def prof(uid, name, n):
            return Profile(id=uid, name=name, playlists=[(f"playlist:{i}", "x") for i in range(n)])
        pages = {"lolamarin": prof("lolamarin", "lolamarin", 0), "marinlola": prof("marinlola", "Otra Persona", 9), "lola.marin": prof("lola.marin", "Lola M.", 3),
                 "lola-marin": prof("lola-marin", "Lola Marin", 1)}
        self.assertEqual(self.find("Lola Marin", pages), ["lola-marin", "lola.marin", "lolamarin"])

    def test_typing_the_username_works_whatever_the_visible_name(self):
        self.assertEqual(self.find("@lola99", {"lola99": Profile(id="lola99", name="Otra Persona")}), ["lola99"])

    def test_random_ids_are_found_once_known(self):
        uid = "x7k2p9q4m1z8"
        pages = {uid: Profile(id=uid, name="lolamar_", playlists=[("playlist:1", "x")]),
                 "lolamar_": Profile(id="lolamar_", name="lolamar_", playlists=[("playlist:2", "y")])}
        self.assertEqual(self.find("lolamar_", pages), ["lolamar_"])
        known = {uid: "lolamar_", "otro": "Pepe"}
        self.assertEqual(self.find("lolamar_", pages, known), [uid, "lolamar_"])
        self.assertEqual(self.find("@LolaMr_", pages, known), [uid])  # con una errata también
        self.assertEqual(self.find("lo", pages, known), [])

    def test_search_link(self):
        self.assertEqual(spotify.search_link(" @Lola  Marín/x"), "https://open.spotify.com/search/Lola%20Mar%C3%ADn%2Fx/users")
        self.assertEqual(spotify.search_link("lolamar_", app=True), "spotify:search:lolamar_")

    def test_nobody(self):
        self.assertEqual(self.find("Nadie Conocido", {}), [])

    def test_network_problems_are_not_nobody(self):
        with self.assertRaisesRegex(SpotifyError, "conectar"):
            self.find("ana", {"ana": SpotifyError("No se pudo conectar")})


if __name__ == "__main__":
    unittest.main()
