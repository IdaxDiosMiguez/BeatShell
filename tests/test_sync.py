"""Playlists sincronizadas con Spotify. Los casos de `sync.json` los pasa también la versión de Kotlin."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("BEATSHELL_HOME", tempfile.mkdtemp(prefix="beatshell-test-"))

from BeatShell.library import PlaylistStore  # noqa: E402
from BeatShell.models import SPOTIFY, Track  # noqa: E402
from BeatShell.sources import Collection, spotify  # noqa: E402
from BeatShell.sync import ASK, AUTO, Change, Sync, compare, merge, playlist_ref  # noqa: E402

CASES = json.loads((Path(__file__).parent / "sync.json").read_text(encoding="utf-8"))
URL = "https://open.spotify.com/playlist/abc123"


def song(i, **kw):
    return Track(title=f"Canción {i}", artist="Grupo", source=SPOTIFY, spotify_uri=f"spotify:track:{i}", **kw)


def col(ids, name="Verano", **kw):
    return Collection(name=name, tracks=[song(i) for i in ids], kind="playlist", source="spotify", url=URL, **kw)


def ids(tracks):
    return "".join(t.spotify_uri[-1] for t in tracks)


class Logic(unittest.TestCase):
    def test_reference(self):
        for c in CASES:
            with self.subTest(c["title"]):
                base = [f"s:{i}" for i in c["base"]]
                change = compare(base, [f"s:{i}" for i in c["spotify"]])
                self.assertEqual([change.added, change.removed, change.moved], c["change"])
                self.assertEqual(change.text, c["text"])
                got = merge([song(i) for i in c["mine"]], base, [song(i) for i in c["spotify"]])
                self.assertEqual(ids(got), c["result"])
                self.assertEqual(len({t.uid for t in got}), len(got))

    def test_bad_json(self):
        self.assertIsNone(Sync.from_dict(None))
        self.assertIsNone(Sync.from_dict({"mode": "x"}))
        self.assertEqual(Sync.from_dict({"mode": "auto", "pending": "??", "ids": 3}).mode, AUTO)

    def test_only_spotify_playlists(self):
        self.assertEqual(playlist_ref("https://open.spotify.com/intl-es/playlist/AbC1?si=2"), "playlist:AbC1")
        self.assertIsNone(playlist_ref("https://open.spotify.com/album/AbC1"))
        self.assertIsNone(playlist_ref(None))

    def test_a_private_or_deleted_one_is_not_an_error_to_retry(self):
        page = b'<script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"status":404}}}</script>'
        with mock.patch.object(spotify, "_get", return_value=page), self.assertRaises(spotify.NotFound):
            spotify.current("playlist:a")

    def test_never_compares_a_cut_list(self):
        def read(n, have):
            with mock.patch.object(spotify, "fetch", return_value=Collection("x", [song(i) for i in range(n)])):
                return spotify.current("playlist:a", have)
        for n, have in ((0, 12), (100, 250)):  # vacía por un fallo · cortada por el límite de la página
            with self.assertRaises(spotify.SpotifyError):
                read(n, have)
        self.assertEqual(len(read(100, 100).tracks), 100)


class Store(unittest.TestCase):
    def setUp(self):
        self.store = PlaylistStore()
        self.store.items = []

    def test_keeps_what_is_yours(self):
        s = self.store
        p, created, _ = s.import_collections([col("ABC")], sync=ASK)
        self.assertEqual((created, p.sync.ids), (1, ["s:A", "s:B", "s:C"]))
        p.tracks[1].path = "/musica/b.mp3"
        uid = p.tracks[1].uid
        s.add(p.id, [song("Z")])
        self.assertEqual(s.check_sync(p.id, col("CBD")), Change(1, 1, True))
        self.assertEqual(ids(p.tracks), "ABCZ")  # mirar no toca nada
        again = PlaylistStore().get(p.id)
        self.assertEqual(again.sync.pending.text, "1 nueva y 1 menos")
        s.apply_sync(p.id, col("CBD", name="Otoño"))
        self.assertEqual(ids(p.tracks), "CZBD")
        self.assertFalse(p.sync.pending)
        self.assertEqual((p.tracks[2].path, p.tracks[2].uid, p.name), ("/musica/b.mp3", uid, "Otoño"))
        s.rename(p.id, "La mía")
        s.apply_sync(p.id, col("CBD", name="Invierno"))
        self.assertEqual(p.name, "La mía")  # el nombre que le pones tú, manda

    def test_reimport_respects_sync(self):
        p, *_ = self.store.import_collections([col("AB")], sync=AUTO)
        self.store.add(p.id, [song("Z")])
        self.store.import_collections([col("ABC")])
        self.assertEqual((ids(p.tracks), p.sync.mode), ("ABZC", AUTO))
        self.store.import_collections([col("ABC")], sync="")
        self.assertIsNone(p.sync)

    def test_turn_on_for_one_you_had(self):
        s = self.store
        p = s.create("Vieja", [song("A"), Track(title="Mía"), song("B")], source_url=URL)
        s.set_sync(p.id, AUTO)
        self.assertEqual((p.sync.ids, p.sync.checked), (["s:A", "s:B"], 0))
        s.set_sync(p.id, ASK)
        self.assertEqual(p.sync.mode, ASK)
        other = s.create("Otra", [song("A")])
        s.set_sync(other.id, AUTO)
        self.assertIsNone(other.sync)  # no viene de Spotify

    def test_only_what_you_add_is_marked(self):
        self.store.import_collections([col("ABC")], sync="ask")
        p = self.store.items[0]
        self.store.add(p.id, [song("X")])
        self.assertEqual([p.only_here(t) for t in p.tracks], [False, False, False, True])
        self.store.set_sync(p.id, "")
        self.assertFalse(any(p.only_here(t) for t in p.tracks))

    def test_likes(self):
        video = Track("Maqueta", "Canal", url="https://www.youtube.com/watch?v=abcdefghijk")
        self.assertTrue(self.store.like(video))
        self.assertTrue(self.store.like(song("A")))
        self.store.add(self.store.likes.id, [song("A")])  # ya estaba
        p = PlaylistStore().likes
        self.assertEqual([t.title for t in p.tracks], [song("A").title, "Maqueta"])
        self.store.move(p.id, 0, 1)  # van por fecha
        self.assertEqual(self.store.likes.tracks[1].title, "Maqueta")
        same = song("B")
        same.url = video.url  # la de Spotify que suena con ese mismo vídeo
        self.assertTrue(self.store.is_liked(same))
        self.assertFalse(self.store.like(same))
        self.assertFalse(self.store.is_liked(video))


if __name__ == "__main__":
    unittest.main()
