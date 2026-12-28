"""Emparejado Spotify → YouTube: que suene la misma grabación y no un directo, un remix o una cover.

    PYTHONPATH=src python -m unittest discover tests
"""

import sys
import types
import unittest
from unittest import mock

# El núcleo de audio (sounddevice) no hace falta para esto.
if "BeatShell.audio" not in sys.modules:
    try:
        import BeatShell.audio  # noqa: F401
    except Exception:  # noqa: BLE001
        stub = types.ModuleType("BeatShell.audio")
        stub.Source = object
        sys.modules["BeatShell.audio"] = stub

from BeatShell.models import Track
from BeatShell.sources import youtube
from BeatShell.sources.matching import Candidate, norm, ranked, score, split_title, versions


def target(title, artist, duration, album=""):
    return Track(title=title, artist=artist, duration=duration, album=album, source="spotify")


def song(title, artist, duration, album="", rank=0):
    return Candidate(Track(title=title, artist=artist, album=album, duration=duration, url=title), title, artist, rank, song=True)


def video(raw, channel, duration, rank=0):
    artist, title = youtube.split_artist_title(raw, channel)
    return Candidate(Track(title=title, artist=artist, duration=duration, url=raw), raw, channel, rank)


class Titles(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(norm("¡Corazón Partío!  "), "corazon partio")
        self.assertEqual(norm("Don't & Can’t"), "dont and cant")
        self.assertEqual(norm(""), "")

    def test_split(self):
        cases = {
            "Hotel California - Live On MTV, 1994": ("hotel california", "live on mtv 1994"),
            "De Música Ligera - Remasterizado 2007": ("de musica ligera", "remasterizado 2007"),
            "(I Can't Get No) Satisfaction - Mono": ("i cant get no satisfaction", "mono"),
            "China (feat. Ozuna)": ("china", "feat ozuna"),
            "Blank Space (Taylor's Version)": ("blank space", "taylors version"),
            "Live": ("live", ""),
            "": ("", ""),
        }
        for title, want in cases.items():
            self.assertEqual(split_title(title), want, title)

    def test_versions_only_whole_words(self):
        self.assertEqual(versions("olive delivery covered wagons remixture"), {"otro artista"})
        self.assertEqual(versions("alive"), set())
        self.assertEqual(versions("en vivo en buenos aires"), {"directo"})
        self.assertEqual(versions("", "MTV Unplugged"), {"directo"})
        self.assertEqual(versions("", "Live Through This"), set())


class Choose(unittest.TestCase):
    def assertChooses(self, tgt, want, *others):
        for order in ([want, *others], [*others, want]):  # da igual en qué puesto salga
            for i, c in enumerate(order):
                c.rank = i
            best = ranked(order, tgt)[0][1]
            self.assertIs(best, want, f"eligió {best.raw_title!r}")

    def test_studio_over_live(self):
        self.assertChooses(
            target("Corazón Partío", "Alejandro Sanz", 346, "Más"),
            song("Corazón Partío", "Alejandro Sanz", 346, "Más"),
            song("Corazón Partío (En Vivo)", "Alejandro Sanz", 348, "El Tren de los Momentos"),
            song("Corazón Partío", "Alejandro Sanz", 347, "La Gira de Más (En Vivo)"),
            video("Alejandro Sanz - Corazón Partío (Directo, Vídeo Oficial)", "Alejandro Sanz", 345))

    def test_live_without_saying_so_is_given_away_by_the_length(self):
        self.assertChooses(
            target("Rayando el sol", "Maná", 250),
            video("Maná - Rayando El Sol", "Fan de Maná", 251),
            video("Maná - Rayando El Sol", "Maná", 318))

    def test_live_when_the_original_is_live(self):
        self.assertChooses(
            target("Love of My Life - Live at Wembley '86", "Queen", 312, "Live at Wembley '86"),
            song("Love of My Life (Live At Wembley Stadium / July 1986)", "Queen", 289, "Live at Wembley Stadium"),
            song("Love Of My Life", "Queen", 217, "A Night At The Opera"),
            song("Love Of My Life (Live at Rock In Rio)", "Queen", 300, "Rock Montreal"))

    def test_same_live_album(self):
        self.assertChooses(
            target("About A Girl - Live", "Nirvana", 217, "MTV Unplugged In New York"),
            song("About a Girl", "Nirvana", 217, "MTV Unplugged in New York"),
            song("About a Girl", "Nirvana", 169, "Bleach"),
            song("About a Girl (Live)", "Nirvana", 190, "Live at Reading"))

    def test_words_that_look_like_live(self):
        self.assertChooses(
            target("Live Forever", "Oasis", 276, "Definitely Maybe"),
            song("Live Forever", "Oasis", 277, "Definitely Maybe"),
            song("Live Forever (Live at Knebworth)", "Oasis", 278, "Knebworth 1996"))
        self.assertChooses(
            target("Alive", "Pearl Jam", 341),
            song("Alive", "Pearl Jam", 341, "Ten"),
            song("Alive (Live)", "Pearl Jam", 340, "Live on Two Legs"))

    def test_remix_both_ways(self):
        plain, remix = song("Body", "Eladio Carrion", 200), song("Body (Remix)", "Eladio Carrion", 234)
        self.assertChooses(target("Body", "Eladio Carrion", 200), plain, remix)
        self.assertChooses(target("Body - Remix", "Eladio Carrion, Rauw Alejandro", 234), remix, plain)

    def test_other_versions(self):
        t = target("Someone Like You", "Adele", 285)
        self.assertChooses(
            t, video("Adele - Someone Like You (Official Music Video)", "Adele", 285),
            video("Someone Like You - Adele (Karaoke Version)", "Sing King", 285),
            video("Adele - Someone Like You (sped up)", "x", 240),
            video("Someone Like You (Adele cover) - Ana", "Ana", 284),
            video("Adele - Someone Like You (Instrumental)", "x", 285),
            video("Adele - Someone Like You | 1 hour", "x", 3600))

    def test_same_title_by_another_artist(self):
        self.assertChooses(
            target("Hallelujah", "Jeff Buckley", 414),
            song("Hallelujah", "Jeff Buckley", 415, "Grace"),
            song("Hallelujah", "Leonard Cohen", 414, "Various Positions"),
            song("Hallelujah", "Pentatonix", 413))

    def test_another_song_by_the_same_artist(self):
        self.assertChooses(
            target("Tu Calorro", "Estopa", 191), song("Tu Calorro", "Estopa", 191), song("Vino Tinto", "Estopa", 191))

    def test_audio_over_music_video_with_intro(self):
        self.assertChooses(
            target("Thriller", "Michael Jackson", 357),
            video("Michael Jackson - Thriller (Audio)", "x", 358),
            video("Michael Jackson - Thriller (Official Video)", "Michael Jackson", 822))

    def test_unknown_durations_do_not_break(self):
        self.assertTrue(score(song("A", "B", None), target("A", "B", None)).sure)
        self.assertGreater(score(song("A", "", 100), target("A", "", 100)).total, 50)

    def test_sure_needs_everything_to_fit(self):
        t = target("Fix You", "Coldplay", 295)
        self.assertTrue(score(song("Fix You", "Coldplay", 296), t).sure)
        for c in (song("Fix You", "Coldplay", 310), song("Fix You (Live)", "Coldplay", 295),
                  song("Fix You", "Otro", 295), song("Yellow", "Coldplay", 295)):
            self.assertFalse(score(c, t).sure, c.raw_title)


class FindMatch(unittest.TestCase):
    def run_match(self, songs, entries, **kw):
        with mock.patch.object(youtube, "search_songs", **songs), \
             mock.patch.object(youtube, "_extract", return_value={"entries": entries}) as ex:
            return youtube.find_match(target("Fix You", "Coldplay", 295), **kw), ex.call_count

    def yt(self, vid, title="Fix You", duration=295.0):
        return Track(title=title, artist="Coldplay", duration=duration, url=f"https://www.youtube.com/watch?v={vid}")

    ENTRY = {"id": "videovideo1", "title": "Coldplay - Fix You (Audio)", "channel": "Coldplay", "duration": 295}

    def test_catalogue_is_enough(self):
        got, calls = self.run_match({"return_value": [self.yt("songsongso1")]}, [self.ENTRY])
        self.assertIn("songsongso1", got.url)
        self.assertEqual(calls, 0)

    def test_falls_back_to_videos(self):
        for songs in ({"return_value": []}, {"side_effect": OSError("sin red")}, {"return_value": [self.yt("songsongso1", "Fix You (Live)")]}):
            got, calls = self.run_match(songs, [self.ENTRY])
            self.assertIn("videovideo1", got.url)
            self.assertEqual(calls, 1)

    def test_exclude_unavailable(self):
        got, _ = self.run_match({"return_value": [self.yt("songsongso1")]}, [self.ENTRY], exclude=["songsongso1"])
        self.assertIn("videovideo1", got.url)

    def test_parse_music_response(self):
        def item(vid, title, sub):
            col = lambda *runs: {"musicResponsiveListItemFlexColumnRenderer": {"text": {"runs": [{"text": r} for r in runs]}}}  # noqa: E731
            return {"musicResponsiveListItemRenderer": {"playlistItemData": {"videoId": vid}, "flexColumns": [col(title), col(*sub)]}}
        data = {"contents": [{"x": [
            item("aaaaaaaaaaa", "Vino Tinto", ["Estopa", " • ", "Destrangis", " • ", "3:19"]),
            item("bbbbbbbbbbb", "Larga", ["Uno", ", ", "Dos", " • ", "1:02:03"]),
            {"musicResponsiveListItemRenderer": {"flexColumns": []}}]}]}
        a, b = youtube._parse_songs(data)
        self.assertEqual((a.title, a.artist, a.album, a.duration), ("Vino Tinto", "Estopa", "Destrangis", 199.0))
        self.assertEqual((b.artist, b.album, b.duration), ("Uno, Dos", "", 3723.0))
        self.assertEqual(youtube._parse_songs({}), [])


if __name__ == "__main__":
    unittest.main()
