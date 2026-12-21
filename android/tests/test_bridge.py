"""Pruebas del puente Python de Android, sin red (yt-dlp y las descargas se simulan).

    PYTHONPATH=android/app/src/main/python:src python -m unittest discover android/tests
"""

import hashlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

import beatshell_android as b

VID = "dQw4w9WgXcQ"


def info(client="android", **extra):
    return {"id": VID, "title": "Rick Astley - Never Gonna Give You Up (Official Video)", "channel": "Rick Astley",
            "duration": 213, "format_id": "18", "url": "https://x.googlevideo.com/a?expire=2000000000",
            "http_headers": {"User-Agent": client}, **extra}


class Links(unittest.TestCase):
    def test_selftest(self):
        self.assertTrue(b.selftest().startswith("ok "))

    def test_extract_link_from_shared_text(self):
        cases = {
            "Escucha esto: https://youtu.be/abc?si=1.": "https://youtu.be/abc?si=1",
            "(https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC)": "https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC",
            "spotify:album:4aawyAB9vmqN3uQ7FjRGTy": "spotify:album:4aawyAB9vmqN3uQ7FjRGTy",
            "spotify:user:pepe.perez": "spotify:user:pepe.perez",
            "estopa": None, "": None, None: None,
        }
        for text, want in cases.items():
            self.assertEqual(b.extract_link(text), want, text)

    def test_classify_every_kind(self):
        from BeatShell.sources import classify
        cases = {
            "https://www.youtube.com/watch?v=" + VID: "youtube_video",
            "https://www.youtube.com/shorts/" + VID: "youtube_video",
            "https://music.youtube.com/watch?v=" + VID + "&list=RDAMVM" + VID: "youtube_video",
            "https://www.youtube.com/watch?v=" + VID + "&list=PLabc": "youtube_playlist",
            "https://music.youtube.com/playlist?list=OLAK5uy_x": "youtube_playlist",
            "https://open.spotify.com/intl-es/track/4uLU6hMCjMI75M1A2tKUQC": "spotify",
            "https://open.spotify.com/user/31abc?si=1": "spotify_user",
            "https://example.com/cancion.mp3": "url",
            "rosalía motomami": "search",
        }
        for text, want in cases.items():
            self.assertEqual(classify(text)[0], want, text)

    def test_other_sites_and_profiles_explain_why(self):
        with self.assertRaisesRegex(RuntimeError, "no es de YouTube ni de Spotify"):
            b.resolve("https://example.com/x")
        with self.assertRaisesRegex(RuntimeError, "perfil de Spotify"):
            b.resolve("https://open.spotify.com/user/31abc")


class Errors(unittest.TestCase):
    def test_friendly(self):
        cases = {
            f"{VID}: Sign in to confirm you’re not a bot. Use --cookies": b.BLOCKED_MSG,
            f"{VID}: Sign in to confirm your age. This video may be inappropriate for some users.": "restricción de edad",
            f"{VID}: Private video. Sign in if you've been granted access": "es privado",
            f"{VID}: Video unavailable": "ya no está disponible",
            f"{VID}: Requested format is not available. Use --list-formats": "no ofrece audio",
            f"{VID}: The uploader has not made this video available in your country": "en tu país",
            f"{VID}: Algo raro": "Algo raro",
        }
        for raw, want in cases.items():
            got = b.friendly(raw)
            self.assertIn(want, got, raw)
            self.assertNotIn(VID, got)

    def test_network_errors_become_connection_errors(self):
        yt = b._yt()
        for raw in ("<urlopen error [Errno 7] No address associated with hostname>", "Read timed out."):
            with mock.patch.object(yt, "_extract", side_effect=yt.YouTubeError(raw)):
                with self.assertRaisesRegex(ConnectionError, "Sin conexión"):
                    b.search("x")

    def test_blocked_network_stops_at_the_first_client(self):
        yt = b._yt()
        with mock.patch.object(yt, "_extract", side_effect=yt.YouTubeError("Sign in to confirm you're not a bot")) as m:
            with self.assertRaises(b.BlockedError):
                b.stream(VID, True)
        self.assertEqual(m.call_count, 1)


class Streams(unittest.TestCase):
    def run_stream(self, fast, side_effect):
        yt = b._yt()
        with mock.patch.object(yt, "_extract", side_effect=side_effect) as m:
            out = json.loads(b.stream(VID, fast))
        return out, [c.kwargs["extractor_args"]["youtube"]["player_client"][0] for c in m.call_args_list]

    def test_fast_uses_the_client_without_wait(self):
        out, clients = self.run_stream(True, lambda *a, **k: info())
        self.assertEqual(clients, ["android"])
        self.assertEqual((out["format"], out["expire"], out["artist"], out["title"]),
                         ("18", 2000000000.0, "Rick Astley", "Never Gonna Give You Up"))
        self.assertEqual(out["headers"], {"User-Agent": "android"})

    def test_falls_back_to_the_next_client(self):
        yt = b._yt()
        answers = [yt.YouTubeError("Requested format is not available"), info(format_id="140", available_at=123)]
        out, clients = self.run_stream(False, answers)
        self.assertEqual(clients, ["android_music", "ios_music"])
        self.assertEqual((out["format"], out["available_at"]), ("140", 123.0))

    def test_all_clients_fail(self):
        yt = b._yt()
        with self.assertRaisesRegex(RuntimeError, "ya no está disponible"):
            self.run_stream(False, [yt.YouTubeError(f"{VID}: Video unavailable")] * 3)

    def test_live_streams_are_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "directos"):
            self.run_stream(True, lambda *a, **k: info(is_live=True))

    def test_url_without_expiry(self):
        self.assertGreater(b._expire("https://x/a"), time.time() + 3600)

    def test_resolve_video(self):
        yt = b._yt()
        with mock.patch.object(yt, "_extract", return_value=info()):
            col = json.loads(b.resolve("Mira https://youtu.be/" + VID))
        self.assertEqual((col["kind"], len(col["tracks"])), ("video", 1))
        self.assertEqual(col["tracks"][0]["url"], "https://www.youtube.com/watch?v=" + VID)


class SearchAndMatch(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(b._yt(), "search_songs", return_value=[])  # sin YouTube Music: solo los vídeos simulados
        self.songs = p.start()
        self.addCleanup(p.stop)

    ENTRIES = [
        {"id": "aaaaaaaaaaa", "title": "Estopa - Vino Tinto (Karaoke)", "channel": "K", "duration": 199},
        {"id": "bbbbbbbbbbb", "title": "Estopa - Vino Tinto (Audio)", "channel": "Estopa", "duration": 200},
        {"id": "ccccccccccc", "title": "[Private video]"},
        {"id": "UCx", "title": "Canal", "ie_key": "YoutubeTab"},
        None,
    ]

    def test_search_drops_private_and_channels(self):
        with mock.patch.object(b._yt(), "_extract", return_value={"entries": self.ENTRIES}):
            col = json.loads(b.search("estopa"))
        self.assertEqual([t["title"] for t in col["tracks"]], ["Vino Tinto (Karaoke)", "Vino Tinto"])
        self.assertEqual(col["kind"], "search")

    def test_match_prefers_the_real_song_over_karaoke(self):
        with mock.patch.object(b._yt(), "_extract", return_value={"entries": self.ENTRIES}):
            got = json.loads(b.match(json.dumps({"title": "Vino Tinto", "artist": "Estopa", "duration": 200, "source": "spotify"})))
        self.assertIn("bbbbbbbbbbb", got["url"])

    def test_match_without_results(self):
        with mock.patch.object(b._yt(), "_extract", return_value={"entries": []}):
            with self.assertRaisesRegex(RuntimeError, "No se encontró"):
                b.match(json.dumps({"title": "zzz"}))

    def test_match_skips_the_excluded_video(self):
        with mock.patch.object(b._yt(), "_extract", return_value={"entries": self.ENTRIES}):
            got = json.loads(b.match(json.dumps({"title": "Vino Tinto", "artist": "Estopa", "duration": 200}), "bbbbbbbbbbb"))
        self.assertIn("aaaaaaaaaaa", got["url"])

    def test_candidates_to_choose_by_hand(self):
        from BeatShell.models import Track
        self.songs.return_value = [Track(title="Vino Tinto", artist="Estopa", album="Destrangis", duration=199.0,
                                         url="https://www.youtube.com/watch?v=sssssssssss")]
        with mock.patch.object(b._yt(), "_extract", return_value={"entries": self.ENTRIES + self.ENTRIES[:1]}):
            got = json.loads(b.match_candidates(json.dumps({"title": "Vino Tinto", "artist": "Estopa", "duration": 200})))["tracks"]
        self.assertEqual([t["url"][-11:] for t in got], ["sssssssssss", "bbbbbbbbbbb", "aaaaaaaaaaa"])
        self.assertEqual(got[2]["title"], "Estopa - Vino Tinto (Karaoke)")

    def test_radio(self):
        many = [{"id": f"video{i:06d}", "title": f"Canción {i}", "channel": "X", "duration": 200} for i in range(40)]
        with mock.patch.object(b._yt(), "_extract", return_value={"title": "Mix", "entries": many}) as m:
            got = json.loads(b.radio(VID))
        self.assertEqual(len(got["tracks"]), 25)
        self.assertIn(f"list=RD{VID}", m.call_args.args[0])

    def test_empty_playlist(self):
        with mock.patch.object(b._yt(), "_extract", return_value={"title": "P", "entries": []}):
            with self.assertRaisesRegex(RuntimeError, "vacía o es privada"):
                b.resolve("https://www.youtube.com/playlist?list=PLabc")


class SpotifyImport(unittest.TestCase):
    def test_import_reports_progress_and_collections(self):
        from BeatShell.models import Track
        from BeatShell.sources import Collection, spotify
        col = Collection(name="Mix", tracks=[Track(title="A", spotify_uri="spotify:track:1", source="spotify")],
                         source="spotify", owner="Ana", url="https://open.spotify.com/playlist/1")
        res = mock.Mock(collections=[col], profile=None, failed=["Rota"])
        seen = []

        def fake(link, progress):
            progress(0, 2, "Mix")
            return res

        progress = mock.Mock(update=lambda f, label: seen.append((f, label)))
        with mock.patch.object(spotify, "import_link", side_effect=fake):
            out = json.loads(b.import_spotify("Mira https://open.spotify.com/playlist/1?si=2", progress))
        self.assertEqual(seen, [(0.0, "1/2 · Mix")])
        self.assertEqual((out["collections"][0]["owner"], out["failed"], out["profile"]), ("Ana", ["Rota"], None))


class SpotifyUser(unittest.TestCase):
    def test_unknown_user_explains_what_to_write(self):
        from BeatShell.sources import spotify
        with mock.patch.object(spotify, "_get", side_effect=spotify.NotFound("404")):
            with self.assertRaisesRegex(RuntimeError, "ningún usuario «pepe» .*Ajustes → Cuenta"):
                b.import_spotify("spotify:user:pepe")

    PAGE = {"entities": {"items": {"spotify:user:ana": {
        "__typename": "User", "name": "Ana", "avatar": {"sources": [{"url": "https://i.scdn.co/image/foto", "width": 300}]},
        "publicPlaylistsV2": {"totalCount": 40, "items": [
            {"_uri": "spotify:playlist:aaa", "data": {"name": "Fiesta", "uri": "spotify:playlist:aaa",
             "images": {"items": [{"sources": [{"url": "https://i/fiesta", "width": None}]}]}}},
            {"_uri": "spotify:playlist:bbb", "data": {"name": "Sin portada", "uri": "spotify:playlist:bbb", "images": {"items": []}}}]}}}}}

    def test_profile_lists_playlists_to_choose(self):
        from BeatShell.sources import spotify
        html = '<script id="initialState" type="text/plain">' + json.dumps(self.PAGE) + "</script>"
        with mock.patch.object(spotify, "_get", return_value=html.encode()):
            got = json.loads(b.spotify_profile("https://open.spotify.com/user/ana?si=1"))
        self.assertEqual((got["name"], got["total"], got["thumb"]), ("Ana", 40, "https://i.scdn.co/image/foto"))
        self.assertEqual(got["playlists"], [
            {"ref": "playlist:aaa", "name": "Fiesta", "cover": "https://i/fiesta", "url": "https://open.spotify.com/playlist/aaa"},
            {"ref": "playlist:bbb", "name": "Sin portada", "cover": None, "url": "https://open.spotify.com/playlist/bbb"}])
        with self.assertRaisesRegex(RuntimeError, "no es un perfil"):
            b.spotify_profile("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")

    def test_people_are_found_by_their_visible_name(self):
        from BeatShell.sources import spotify
        html = '<script id="initialState" type="text/plain">' + json.dumps(self.PAGE) + "</script>"

        def get(url, *_a, **_k):
            if url.rstrip("/").endswith("/anagarcia"):
                return html.encode()
            raise spotify.NotFound("no")

        with mock.patch.object(spotify, "_get", side_effect=get):
            got = json.loads(b.find_users("Ana García"))
            self.assertEqual([(p["id"], p["name"], p["total"]) for p in got], [("anagarcia", "Ana", 40)])
            self.assertEqual(got[0]["playlists"][0]["cover"], "https://i/fiesta")
            self.assertEqual(json.loads(b.find_users("Nadie Así")), [])

    def test_only_the_chosen_playlists_are_imported(self):
        from BeatShell.models import Track
        from BeatShell.sources import Collection, spotify
        read = []

        def fetch(ref, *_):
            read.append(ref)
            if ref == "playlist:rota":
                raise spotify.SpotifyError("no")
            return Collection(name=ref, tracks=[] if ref == "playlist:vacia" else [Track(title="A", thumb="x")])

        with mock.patch.object(spotify, "fetch", side_effect=fetch):
            got = json.loads(b.import_spotify_playlists(json.dumps([["playlist:a", "A"], ["playlist:rota", "Rota"], ["playlist:vacia", "Vacía"]])))
            self.assertEqual(read, ["playlist:a", "playlist:rota", "playlist:vacia"])
            self.assertEqual(([c["name"] for c in got["collections"]], got["failed"]), (["playlist:a"], ["Rota", "Vacía"]))
            with self.assertRaisesRegex(RuntimeError, "no ha dejado leer"):
                b.import_spotify_playlists(json.dumps([["playlist:vacia", "Vacía"]]))

    def test_encoded_names_are_decoded(self):
        from BeatShell.sources import spotify
        prof = spotify.Profile(id="x", name="X", playlists=[])
        with mock.patch.object(spotify, "user_playlists", return_value=prof) as m:
            with self.assertRaisesRegex(RuntimeError, "no tiene playlists públicas"):
                b.import_spotify("spotify:user:spotifyespa%C3%B1a")
        self.assertEqual(m.call_args.args[0], "spotifyespaña")


class UpdateYtdlp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(b, "_YTDLP_DIR", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.wheel = os.path.join(self.tmp.name, "yt_dlp.whl")

    def pypi(self, version, blob=b"rueda", sha=None, requires=">=3.10"):
        data = {"info": {"version": version, "requires_python": requires}, "urls": [
            {"packagetype": "bdist_wheel", "filename": "yt_dlp-py3-none-any.whl", "url": "https://files/x.whl",
             "digests": {"sha256": sha or hashlib.sha256(blob).hexdigest()}}]}
        return mock.patch("urllib.request.urlopen", side_effect=lambda req, timeout: io.BytesIO(
            json.dumps(data).encode() if "pypi.org" in req.full_url else blob))

    def test_downloads_and_verifies(self):
        with self.pypi("9999.1.1"):
            self.assertEqual(json.loads(b.update_ytdlp()), {"version": "9999.1.1", "updated": True})
        self.assertTrue(os.path.exists(self.wheel))
        b.reset_ytdlp()
        self.assertFalse(os.path.exists(self.wheel))
        b.reset_ytdlp()  # dos veces no falla

    def test_already_up_to_date(self):
        with self.pypi(b.ytdlp_version()):
            self.assertFalse(json.loads(b.update_ytdlp())["updated"])

    def test_corrupt_download_is_discarded(self):
        with self.pypi("9999.1.1", sha="0" * 64), self.assertRaisesRegex(RuntimeError, "corrupta"):
            b.update_ytdlp()
        self.assertFalse(os.path.exists(self.wheel))

    def test_needs_newer_python(self):
        with self.pypi("9999.1.1", requires=">=3.99"), self.assertRaisesRegex(RuntimeError, "actualiza la app"):
            b.update_ytdlp()

    def make_wheel(self, version, body="x = 1"):
        with zipfile.ZipFile(self.wheel, "w") as z:
            z.writestr("yt_dlp/__init__.py", body)
            z.writestr("yt_dlp/version.py", f"__version__ = '{version}'\n")

    def use(self):
        """Prueba la rueda sin dejar rastro en los módulos ya cargados."""
        saved = {n: m for n, m in sys.modules.items() if n.split(".")[0] == "yt_dlp"}
        path = list(sys.path)
        for n in saved:
            del sys.modules[n]
        try:
            return b._use_updated_ytdlp(self.wheel)
        finally:
            for n in [n for n in sys.modules if n.split(".")[0] == "yt_dlp"]:
                del sys.modules[n]
            sys.modules.update(saved)
            sys.path[:] = path

    def test_newer_wheel_is_used(self):
        self.make_wheel("9999.1.1")
        self.assertTrue(self.use())

    def test_older_wheel_than_the_apk_is_removed(self):
        self.make_wheel("2020.1.1")
        with mock.patch.object(b, "_bundled_version", return_value="2026.11.23"):
            self.assertFalse(self.use())
        self.assertFalse(os.path.exists(self.wheel))

    def test_broken_wheels_are_removed(self):
        self.make_wheel("9999.1.1", body="raise ImportError('rota')")
        self.assertFalse(self.use())
        self.assertFalse(os.path.exists(self.wheel))
        with open(self.wheel, "wb") as f:
            f.write(b"esto no es un zip")
        self.assertFalse(self.use())
        self.assertFalse(os.path.exists(self.wheel))


if __name__ == "__main__":
    unittest.main()
