import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data-pipeline"))
from aggregator import _game8_countdown_seconds, _game8_server_times, _harmonize_prydwen_rows, _prydwen_weapon_banners, _remove_stale_prydwen_rows, _source_health_entry, banner_snapshot, game8_banner_snapshot, prydwen_banner_snapshot


GAME8_OVERVIEW_HTML = """
<p>Version 3.7 Details are Out</p>
<h2>Current Banners in Wuthering Waves</h2>
<h3>Banner Schedule and Countdown</h3>
<table>
  <tr><td>Banner Schedule Duration</td></tr>
  <tr><td>September 30, 2026 to October 22, 2026</td></tr>
  <tr><td>America</td><td>11d 5h 31m 30s</td></tr>
  <tr><td>Europe</td><td>10d 23h 31m 30s</td></tr>
  <tr><td>Asia</td><td>10d 16h 31m 30s</td></tr>
  <tr><td>HMT / SEA</td><td>10d 16h 31m 30s</td></tr>
</table>
<h3>Phase 1 - Hsin with Iuno and Chisa Reruns</h3>
<table>
  <tr><td>Character Banners</td><td>Featured Characters</td></tr>
  <tr><td>5★ Limited Rate-Up:</td><td>
    <a href="/games/Wuthering-Waves/archives/hsin"><img alt="Hsin Banner - Scarlet Lily"/>Hsin Banner</a>
    <a href="/games/Wuthering-Waves/archives/iuno"><img alt="Iuno Banner - Jade Woven"/>Iuno Banner</a>
    <a href="/games/Wuthering-Waves/archives/chisa"><img alt="Chisa Banner - Ulterior Motive"/>Chisa Banner</a>
    4★ Rate-Up: <a href="/games/Wuthering-Waves/archives/buling">Buling</a>
  </td></tr>
</table>
<h2>Next Upcoming Banners in Wuthering Waves</h2>
<h3>Suoming with Multiple Reruns</h3>
<table>
  <tr><td>Phase 2 Banners (October 22, 2026 - November 11, 2026)</td></tr>
  <tr>
    <td><a href="/games/Wuthering-Waves/archives/suoming"><img alt="Suoming Banner - Nine Deaths, One Unbent Heart"/>Suoming Banner</a></td>
    <td><a href="/games/Wuthering-Waves/archives/lynae"><img alt="Lynae Banner - Undefined Spectrum"/>Lynae Rerun Banner</a></td>
    <td><a href="/games/Wuthering-Waves/archives/lucilla"><img alt="Lucilla Banner - Tomorrow in the Frame"/>Lucilla Rerun Banner</a></td>
  </tr>
</table>
<h3>Signature Weapons Also Available</h3>
<table><tr><td><a href="/games/Wuthering-Waves/archives/unspoken-rue">Unspoken Rue Banner</a></td>
<td><a href="/games/Wuthering-Waves/archives/spectrum-blaster">Spectrum Blaster Banner</a></td>
<td><a href="/games/Wuthering-Waves/archives/freeze-frame">Freeze Frame Banner</a></td></tr></table>
"""


class Game8ScheduleParsingTest(unittest.TestCase):
    def test_evergreen_overview_countdowns_build_current_and_upcoming_server_schedules(self):
        overview_url = "https://game8.co/games/Wuthering-Waves/archives/453303"
        now = "2026-10-11T09:04:41.579960Z"
        overview = BeautifulSoup(GAME8_OVERVIEW_HTML, "html.parser")

        snapshots = game8_banner_snapshot(
            {"id": "game8-banner-schedule"}, overview, overview.get_text(" ", strip=True), overview_url, now
        )

        self.assertEqual(["Hsin, Iuno, Chisa", "Suoming, Lynae, Lucilla"], [row["title"] for row in snapshots])
        self.assertEqual([1, 2], [row["phase"] for row in snapshots])
        self.assertEqual(["CURRENT", "UPCOMING"], [row["scheduleStatus"] for row in snapshots])
        current, upcoming = snapshots
        self.assertEqual({"AMERICA", "EUROPE", "ASIA", "HMT", "SEA"}, set(current["serverTimes"]))
        self.assertEqual("2026-10-22T01:36:11.579960Z", current["serverTimes"]["SEA"]["endAt"])
        self.assertEqual("2026-09-30T01:36:11.579960Z", current["serverTimes"]["SEA"]["startAt"])
        self.assertNotEqual(current["serverTimes"]["AMERICA"], current["serverTimes"]["SEA"])
        self.assertEqual(current["serverTimes"]["HMT"], current["serverTimes"]["SEA"])
        self.assertEqual(current["serverTimes"]["SEA"]["endAt"], upcoming["serverTimes"]["SEA"]["startAt"])
        self.assertEqual("2026-11-11T01:36:11.579960Z", upcoming["serverTimes"]["SEA"]["endAt"])
        self.assertIn("published calendar-day spans", upcoming["timingBasis"])

    def test_all_banners_current_and_next_link_order_is_discovered(self):
        overview_url = "https://game8.co/games/Wuthering-Waves/archives/453303"
        root = BeautifulSoup(
            '<a href="/games/Wuthering-Waves/archives/453303">All Banners - Current, Upcoming, and Next (Gacha)</a>',
            "html.parser",
        )
        response = SimpleNamespace(encoding="utf-8", url=overview_url)
        with patch("aggregator._bounded_game8_get", return_value=(response, GAME8_OVERVIEW_HTML.encode())):
            snapshots = game8_banner_snapshot(
                {"id": "game8-banner-schedule"}, root, root.get_text(" ", strip=True),
                "https://game8.co/games/Wuthering-Waves/archives", "2026-10-11T09:04:41.579960Z"
            )
        self.assertEqual(2, len(snapshots))
        self.assertEqual(overview_url, snapshots[0]["sourceUrls"][0])

    def test_stable_overview_fallback_is_used_when_archive_has_no_link(self):
        overview_url = "https://game8.co/games/Wuthering-Waves/archives/453303"
        root = BeautifulSoup("<p>Game8 archive</p>", "html.parser")
        response = SimpleNamespace(encoding="utf-8", url=overview_url)
        with patch("aggregator._bounded_game8_get", return_value=(response, GAME8_OVERVIEW_HTML.encode())):
            snapshots = game8_banner_snapshot(
                {"id": "game8-banner-schedule", "overviewUrl": overview_url}, root,
                root.get_text(" ", strip=True), "https://game8.co/games/Wuthering-Waves/archives",
                "2026-10-11T09:04:41.579960Z",
            )
        self.assertEqual(2, len(snapshots))
        self.assertEqual(overview_url, snapshots[0]["sourceUrls"][0])

    def test_character_named_links_in_live_sections_discover_game8_timing_articles(self):
        page = BeautifulSoup("""
            <h2>Current Banners in Wuthering Waves</h2>
            <h3>Phase 1 - Hsin</h3>
            <a href="/games/Wuthering-Waves/archives/101">Hsin</a>
            <a href="/games/Wuthering-Waves/archives/102">Chisa</a>
            <a href="/games/Wuthering-Waves/archives/103">Iuno</a>
            <h2>Next Upcoming Banners in Wuthering Waves</h2>
            <h3>Phase 2</h3>
            <a href="/games/Wuthering-Waves/archives/104">Suoming</a>
            <a href="/games/Wuthering-Waves/archives/105">Lynae</a>
            <a href="/games/Wuthering-Waves/archives/106">Lucilla</a>
        """, "html.parser")
        times = {server: {"startAt": "2026-09-30T01:00:00Z", "endAt": "2026-10-22T01:00:00Z"}
                 for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")}
        upcoming_times = {server: {"startAt": "2026-10-22T01:00:00Z", "endAt": "2026-11-11T01:00:00Z"}
                          for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")}

        def article(url):
            article_id = url.rsplit("/", 1)[-1]
            phase_two = article_id in {"104", "105", "106"}
            names = {"101": "Hsin", "102": "Chisa", "103": "Iuno",
                     "104": "Suoming", "105": "Lynae", "106": "Lucilla"}
            return {"name": names[article_id], "version": "3.7", "phase": 2 if phase_two else 1,
                    "serverTimes": upcoming_times if phase_two else times, "url": url}

        with patch("aggregator._game8_banner_article", side_effect=article):
            snapshots = game8_banner_snapshot(
                {"id": "game8-banner-schedule"}, page, page.get_text(" ", strip=True),
                "https://game8.co/games/Wuthering-Waves/archives/453303", "2026-10-11T09:04:41Z",
            )

        self.assertEqual(["Hsin, Chisa, Iuno", "Suoming, Lynae, Lucilla"], [row["title"] for row in snapshots])
        self.assertEqual(["CURRENT", "UPCOMING"], [row["scheduleStatus"] for row in snapshots])
        self.assertTrue(all(set(row["serverTimes"]) == {"AMERICA", "EUROPE", "ASIA", "HMT", "SEA"}
                            for row in snapshots))

    def test_direct_overview_is_tried_when_archive_index_fetch_fails(self):
        overview_url = "https://game8.co/games/Wuthering-Waves/archives/453303"
        response = SimpleNamespace(encoding="utf-8", url=overview_url)
        with patch("aggregator.bounded_get", side_effect=[OSError("archive index unavailable"),
                                                           (response, GAME8_OVERVIEW_HTML.encode())]):
            snapshots = banner_snapshot({
                "id": "game8-banner-schedule", "snapshotType": "game8",
                "url": "https://game8.co/games/Wuthering-Waves/archives", "overviewUrl": overview_url,
            })
        self.assertEqual(2, len(snapshots))
        self.assertEqual({"AMERICA", "EUROPE", "ASIA", "HMT", "SEA"}, set(snapshots[0]["serverTimes"]))

    def test_labeled_countdown_card_layout_is_parsed(self):
        self.assertEqual(11 * 86400 + 5 * 3600 + 31 * 60 + 30,
                         _game8_countdown_seconds("Countdown: 11 days, 5 hours, 31 minutes and 30 seconds remaining."))
        html = """
        <h2>Current Banners in Wuthering Waves</h2>
        <h3>Banner Schedule and Countdown</h3>
        <div><p>September 30, 2026 to October 22, 2026</p>
          <div><span>America</span><span>Countdown: 11 days, 5 hours, 31 minutes and 30 seconds remaining.</span></div>
          <div><span>Europe</span><span>Countdown: 10 days, 23 hours, 31 minutes and 30 seconds remaining.</span></div>
          <div><span>Asia</span><span>Countdown: 10 days, 16 hours, 31 minutes and 30 seconds remaining.</span></div>
          <div><span>HMT / SEA</span><span>Countdown: 10 days, 16 hours, 31 minutes and 30 seconds remaining.</span></div>
        </div>
        <h3>Phase 1 - Hsin</h3>
        <table><tr><td>Character Banners</td><td>Featured Characters</td></tr>
          <tr><td>5★ Limited Rate-Up:</td><td><a href="/games/Wuthering-Waves/archives/hsin"><img alt="Hsin"/></a></td></tr></table>
        <h2>Next Upcoming Banners in Wuthering Waves</h2>
        <h3>Phase 2 Banners</h3><p>October 22, 2026 - November 11, 2026</p>
        <table><tr><td>Character Banners</td><td>Featured Characters</td></tr>
          <tr><td>5★ Limited Rate-Up:</td><td><a href="/games/Wuthering-Waves/archives/suoming"><img alt="Suoming"/></a></td></tr></table>
        """
        soup = BeautifulSoup("<p>Version 3.7 details</p>" + html, "html.parser")
        now = "2026-10-11T09:04:41.579960Z"
        snapshots = game8_banner_snapshot(
            {"id": "game8-banner-schedule"}, soup, soup.get_text(" ", strip=True),
            "https://game8.co/games/Wuthering-Waves/archives/453303", now,
        )
        self.assertEqual(2, len(snapshots))
        self.assertEqual({"AMERICA", "EUROPE", "ASIA", "HMT", "SEA"}, set(snapshots[0]["serverTimes"]))
        self.assertEqual(snapshots[0]["serverTimes"]["HMT"], snapshots[0]["serverTimes"]["SEA"])
        self.assertEqual(snapshots[0]["serverTimes"]["SEA"]["endAt"], snapshots[1]["serverTimes"]["SEA"]["startAt"])

    def test_alternate_live_heading_and_roman_phase_labels_are_parsed(self):
        html = GAME8_OVERVIEW_HTML.replace("Current Banners in Wuthering Waves", "Active Character Banners")
        html = html.replace("Next Upcoming Banners in Wuthering Waves", "Upcoming Character Banners")
        html = html.replace("Phase 2 Banners", "Phase II Banners")
        soup = BeautifulSoup(html, "html.parser")
        snapshots = game8_banner_snapshot(
            {"id": "game8-banner-schedule"}, soup, soup.get_text(" ", strip=True),
            "https://game8.co/games/Wuthering-Waves/archives/453303", "2026-10-11T09:04:41.579960Z",
        )
        self.assertEqual(2, len(snapshots))
        self.assertEqual([1, 2], [row["phase"] for row in snapshots])
        self.assertEqual("UPCOMING", snapshots[1]["scheduleStatus"])

    def test_game8_times_attach_to_prydwen_row_when_roster_differs_but_phase_is_unique(self):
        times = {server: {"startAt": "2026-09-30T01:00:00Z", "endAt": "2026-10-22T01:00:00Z"}
                 for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")}
        game8 = {
            "snapshotType": "game8", "title": "Hsin, Chisa, Iuno", "version": "3.7", "phase": 1,
            "scheduleStatus": "CURRENT", "sourceLabel": "Game8 Banner Schedule",
            "sourceUrls": ["https://game8.co/current"], "confidence": 0.9, "serverTimes": times,
            "startAt": "2026-09-30T01:00:00Z", "endAt": "2026-10-22T01:00:00Z",
        }
        prydwen = {
            "snapshotType": "prydwen", "title": "Hsin, Chisa", "version": "3.7", "phase": 1,
            "scheduleStatus": "CURRENT", "sourceLabel": "Prydwen Banner Overview",
            "sourceUrls": ["https://www.prydwen.gg/wuthering-waves/banners"], "confidence": 0.9,
        }

        _harmonize_prydwen_rows([game8, prydwen])

        self.assertEqual(times, prydwen["serverTimes"])
        self.assertEqual("2026-09-30T01:00:00Z", prydwen["startAt"])
        self.assertEqual("2026-10-22T01:00:00Z", prydwen["endAt"])

    def test_ambiguous_game8_phase_times_are_not_guessed(self):
        times = {server: {"startAt": "2026-09-30T01:00:00Z", "endAt": "2026-10-22T01:00:00Z"}
                 for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")}
        game8_rows = [{
            "snapshotType": "game8", "title": title, "version": "3.7", "phase": 1,
            "scheduleStatus": "CURRENT", "sourceLabel": "Game8 Banner Schedule",
            "sourceUrls": ["https://game8.co/" + title], "confidence": 0.9, "serverTimes": times,
            "startAt": "2026-09-30T01:00:00Z", "endAt": "2026-10-22T01:00:00Z",
        } for title in ("Other, Names, Here", "Different, Names, Here")]
        prydwen = {
            "snapshotType": "prydwen", "title": "Hsin, Chisa", "version": "3.7", "phase": 1,
            "scheduleStatus": "CURRENT", "sourceLabel": "Prydwen Banner Overview",
            "sourceUrls": ["https://www.prydwen.gg/wuthering-waves/banners"], "confidence": 0.9,
        }

        _harmonize_prydwen_rows([*game8_rows, prydwen])

        self.assertFalse(prydwen.get("serverTimes"))

    def test_overview_is_rejected_cleanly_if_any_server_timing_is_missing(self):
        html = GAME8_OVERVIEW_HTML.replace(
            '  <tr><td>HMT / SEA</td><td>10d 16h 31m 30s</td></tr>', ''
        )
        soup = BeautifulSoup(html, "html.parser")
        self.assertIsNone(game8_banner_snapshot(
            {"id": "game8-banner-schedule"}, soup, soup.get_text(" ", strip=True),
            "https://game8.co/games/Wuthering-Waves/archives/453303", "2026-10-11T09:04:41.579960Z",
        ))

    def test_extracts_all_server_times_and_keeps_hmt_sea_as_separate_keys(self):
        soup = BeautifulSoup("""
            <table>
              <tr><td>America (UTC-4)</td><td>Oct 11, 2026 at 10:00 AM - Oct 22, 2026 at 9:59 AM</td></tr>
              <tr><td>Europe (UTC+2)</td><td>Oct 11, 2026 at 10:00 AM - Oct 22, 2026 at 9:59 AM</td></tr>
              <tr><td>Asia (UTC+9)</td><td>Oct 11, 2026 at 10:00 AM - Oct 22, 2026 at 9:59 AM</td></tr>
              <tr><td>HMT / SEA (UTC+8)</td><td>Oct 11, 2026 at 10:00 AM - Oct 22, 2026 at 9:59 AM</td></tr>
            </table>
        """, "html.parser")

        times = _game8_server_times(soup)

        self.assertEqual({"AMERICA", "EUROPE", "ASIA", "HMT", "SEA"}, set(times))
        self.assertEqual("2026-10-11T14:00:00Z", times["AMERICA"]["startAt"])
        self.assertEqual("2026-10-11T08:00:00Z", times["EUROPE"]["startAt"])
        self.assertEqual("2026-10-11T01:00:00Z", times["ASIA"]["startAt"])
        self.assertEqual(times["HMT"], times["SEA"])
        self.assertEqual("2026-10-11T02:00:00Z", times["SEA"]["startAt"])
        self.assertEqual("2026-10-22T01:59:00Z", times["SEA"]["endAt"])

    def test_combined_hmt_sea_row_wins_if_site_lists_individual_rows_too(self):
        soup = BeautifulSoup("""
            <table>
              <tr><td>HMT (UTC+8)</td><td>Oct 11, 2026 at 9:00 AM - Oct 22, 2026 at 8:59 AM</td></tr>
              <tr><td>SEA (UTC+8)</td><td>Oct 11, 2026 at 11:00 AM - Oct 22, 2026 at 10:59 AM</td></tr>
              <tr><td>HMT / SEA (UTC+8)</td><td>Oct 11, 2026 at 10:00 AM - Oct 22, 2026 at 9:59 AM</td></tr>
            </table>
        """, "html.parser")

        times = _game8_server_times(soup)

        self.assertEqual(times["HMT"], times["SEA"])
        self.assertEqual("2026-10-11T02:00:00Z", times["HMT"]["startAt"])

    def test_parses_abbreviated_months_and_split_start_end_rows(self):
        soup = BeautifulSoup("""
            <table>
              <tr><td>America (UTC-4)</td></tr>
              <tr><td>Start Date</td><td>Sep. 30, 2026 at 10:00 AM</td></tr>
              <tr><td>End Date</td><td>Oct. 22, 2026 at 8:30 AM</td></tr>
              <tr><td>Europe (UTC+2)</td><td>Sep. 30, 2026 at 10:00 AM - Oct. 22, 2026 at 8:30 AM</td></tr>
            </table>
        """, "html.parser")

        times = _game8_server_times(soup)

        self.assertEqual("2026-09-30T14:00:00Z", times["AMERICA"]["startAt"])
        self.assertEqual("2026-10-22T12:30:00Z", times["AMERICA"]["endAt"])
        self.assertEqual("2026-09-30T08:00:00Z", times["EUROPE"]["startAt"])

    def test_source_health_separates_fetch_failures_from_parser_failures(self):
        import requests

        fetch = _source_health_entry("game8-banner-schedule", requests.HTTPError("503"))
        parse = _source_health_entry("game8-banner-schedule", "No schedule rows parsed", stage="parse")

        self.assertEqual("fetch", fetch["stage"])
        self.assertEqual("parse", parse["stage"])


class PrydwenBannerParsingTest(unittest.TestCase):
    def test_teaser_parser_ignores_related_guides_and_keeps_character_card(self):
        soup = BeautifulSoup("""
            <h2>Upcoming Banners</h2>
            <h3>Patch 3.8 Expected Banners</h3>
            <div><a href="https://www.prydwen.gg/wuthering-waves/characters/lynae">
              <img alt="Lynae" />
            </a></div>
            <h3>Teased banner status</h3>
            <div><a aria-label="Open Lunara" href="https://www.prydwen.gg/wuthering-waves/characters/lunara"></a>
            <a href="https://www.prydwen.gg/wuthering-waves/characters/lunara">
              <img alt="Lunara" />
            </a></div>
            <h2>Summon Rules</h2>
            <h2>Related Pages</h2>
            <a href="https://www.prydwen.gg/wuthering-waves/guides/introduction">Introduction to the game</a>
            <a href="https://www.prydwen.gg/wuthering-waves/guides/reroll">Reroll Guide</a>
            <a href="https://www.prydwen.gg/wuthering-waves/guides/beginner">Beginner Guide</a>
        """, "html.parser")

        snapshots = prydwen_banner_snapshot(soup, soup.get_text(" ", strip=True),
                                            "https://www.prydwen.gg/wuthering-waves/banners", "2026-10-11T00:00:00Z")

        teased = [row for row in snapshots if row["scheduleStatus"] == "TEASED"]
        upcoming = [row for row in snapshots if row["scheduleStatus"] == "UPCOMING"]
        self.assertEqual(["Lunara"], [row["title"] for row in teased])
        self.assertEqual(["Lynae"], [row["title"] for row in upcoming])
        self.assertNotIn("Introduction to the game", " ".join(row["title"] for row in snapshots))

    def test_ambiguous_patch_heading_is_not_mislabeled_and_unscheduled_entry_becomes_next_version_tease(self):
        soup = BeautifulSoup("""
            <h2>Upcoming Banners</h2>
            <h3>Patch 3.6 and Patch 3.7 Expected Banners</h3>
            <div><a href="https://www.prydwen.gg/wuthering-waves/characters/lynae"><img alt="Lynae"/></a></div>
            <h3>Teased banner status</h3>
            <div><a href="https://www.prydwen.gg/wuthering-waves/characters/lily"><img alt="Lily"/></a></div>
            <h2>Summon Rules</h2>
        """, "html.parser")
        snapshots = prydwen_banner_snapshot(soup, soup.get_text(" ", strip=True),
                                            "https://www.prydwen.gg/wuthering-waves/banners", "2026-10-11T00:00:00Z")
        upcoming = next(row for row in snapshots if row["title"] == "Lynae")
        self.assertIsNone(upcoming["version"])
        self.assertEqual("UPCOMING", upcoming["scheduleStatus"])
        tagged_rows = [{**row, "snapshotType": "prydwen"} for row in snapshots]
        tagged_rows = _harmonize_prydwen_rows(tagged_rows, "3.7")
        teaser = next(row for row in tagged_rows if row["title"] == "Lily")
        self.assertEqual("TEASED", teaser["scheduleStatus"])
        self.assertEqual("3.8", teaser["version"])
        tagged = [{**row, "snapshotType": "prydwen"} for row in snapshots]
        tagged.append({"snapshotType": "prydwen", "version": "3.6", "title": "Old", "scheduleStatus": "UPCOMING"})
        kept = _remove_stale_prydwen_rows(tagged, "3.7")
        self.assertFalse(any(row.get("version") == "3.6" for row in kept))
        self.assertTrue(any(row["scheduleStatus"] == "TEASED" for row in kept))

    def test_prydwen_lifecycle_rows_inherit_matching_game8_names_and_server_times(self):
        game8 = {
            "snapshotType": "game8", "title": "Hsin, Chisa, Iuno", "version": "3.7", "phase": 1,
            "scheduleStatus": "CURRENT", "sourceLabel": "Game8 Banner Schedule",
            "sourceUrls": ["https://game8.co/current"], "confidence": 0.9,
            "serverTimes": {server: {"startAt": "2026-09-30T01:00:00Z", "endAt": "2026-10-22T01:00:00Z"}
                            for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")},
        }
        prydwen = {
            "snapshotType": "prydwen", "title": "Hsin, Buling, Taoqi, Chisa, Iuno", "version": "3.7", "phase": 1,
            "scheduleStatus": "CURRENT", "sourceLabel": "Prydwen Banner Overview",
            "sourceUrls": ["https://www.prydwen.gg/wuthering-waves/banners"], "confidence": 0.9,
        }
        teased = {"snapshotType": "prydwen", "title": "Lily", "version": None, "phase": None,
                  "scheduleStatus": "TEASED", "sourceUrls": []}
        rows = _harmonize_prydwen_rows([game8, prydwen, teased])
        self.assertEqual(game8["title"], prydwen["title"])
        self.assertEqual(game8["serverTimes"], prydwen["serverTimes"])
        self.assertEqual("Game8 Banner Schedule + Prydwen Banner Overview", prydwen["sourceLabel"])
        self.assertEqual("TEASED", rows[2]["scheduleStatus"])

    def test_game8_supplies_featured_five_star_names_without_inventing_dates(self):
        game8 = {
            "snapshotType": "game8", "title": "Hsin, Chisa, Iuno", "version": "3.7", "phase": 1,
            "scheduleStatus": "CURRENT", "sourceLabel": "Game8 Banner Schedule", "sourceUrls": [],
        }
        prydwen = {
            "snapshotType": "prydwen", "title": "Hsin, Buling, Taoqi, Chisa, Iuno", "version": "3.7", "phase": 1,
            "scheduleStatus": "CURRENT", "sourceLabel": "Prydwen Banner Overview", "sourceUrls": [],
        }

        _harmonize_prydwen_rows([game8, prydwen], "3.7")

        self.assertEqual("Hsin, Chisa, Iuno", prydwen["title"])
        self.assertNotIn("startAt", prydwen)
        self.assertFalse(prydwen.get("serverTimes"))

    def test_multi_character_phase_less_prydwen_row_becomes_teased_for_next_version(self):
        row = {
            "snapshotType": "prydwen", "title": "Lynae, Lucilla, Suoming", "version": None, "phase": None,
            "scheduleStatus": "UPCOMING", "sourceLabel": "Prydwen Banner Overview", "sourceUrls": [],
        }

        _harmonize_prydwen_rows([row], "3.7")

        self.assertEqual("TEASED", row["scheduleStatus"])
        self.assertEqual("3.8", row["version"])

    def test_teaser_section_without_character_cards_produces_no_teaser(self):
        soup = BeautifulSoup("""
            <h2>Upcoming Banners</h2>
            <h3>Teased banner status</h3>
            <p>Teased banners stay separate until a phase is confirmed.</p>
            <h2>Related Pages</h2>
            <a href="https://www.prydwen.gg/wuthering-waves/guides/introduction">Introduction to the game</a>
            <a href="https://www.prydwen.gg/wuthering-waves/guides/reroll">Reroll Guide</a>
        """, "html.parser")

        snapshots = prydwen_banner_snapshot(soup, soup.get_text(" ", strip=True),
                                            "https://www.prydwen.gg/wuthering-waves/banners", "2026-10-11T00:00:00Z")

        self.assertIsNone(snapshots)

    def test_prydwen_banner_snapshot_scrapes_featured_weapons(self):
        soup = BeautifulSoup("""
            <h2>Upcoming Banners</h2>
            <h3>Patch 3.8 Expected Banners</h3>
            <div>
              <a href="https://www.prydwen.gg/wuthering-waves/characters/lily"><img alt="Lily" /></a>
              <a href="https://www.prydwen.gg/wuthering-waves/weapons/unfading-blossom"><img alt="Unfading Blossom" /></a>
            </div>
        """, "html.parser")

        with patch("aggregator.fandom_image", return_value="https://fandom.com/image.png"):
            snapshots = prydwen_banner_snapshot(soup, soup.get_text(" ", strip=True),
                                                "https://www.prydwen.gg/wuthering-waves/banners", "2026-10-11T00:00:00Z")

        self.assertIsNotNone(snapshots)
        self.assertEqual("Lily", snapshots[0]["title"])
        self.assertEqual("Unfading Blossom", snapshots[0].get("weapon"))
        self.assertEqual("https://fandom.com/image.png", snapshots[0].get("weaponImages", {}).get("Unfading Blossom"))

    def test_prydwen_tba_cards_override_mismatched_container_header(self):
        soup = BeautifulSoup("""
            <h2>Upcoming Banners</h2>
            <h3>Patch 3.8 Expected Banners</h3>
            <article class="banner-card character-banner-card featured upcoming-banner-card">
              <div class="banner-art anna">
                <a href="https://www.prydwen.gg/wuthering-waves/characters/anna"><img src="/anna.png" alt="Anna" /></a>
              </div>
              <div class="banner-body">
                <div>Patch 4.0 Phase 1</div>
                <div>Expected start TBA</div>
                <div>Anna is the upcoming limited 5-star expected to debut in Patch 4.0 Phase 1.</div>
              </div>
            </article>
            <article class="banner-card character-banner-card featured upcoming-banner-card">
              <div class="banner-art april">
                <a href="https://www.prydwen.gg/wuthering-waves/characters/april"><img src="/april.png" alt="April" /></a>
              </div>
              <div class="banner-body">
                <div>Patch 4.X</div>
                <div>Expected start TBA</div>
                <div>April is the upcoming limited 5-star expected to debut in Patch 4.X.</div>
              </div>
            </article>
        """, "html.parser")

        with patch("aggregator.fandom_image", return_value="https://fandom.com/image.png"):
            snapshots = prydwen_banner_snapshot(soup, soup.get_text(" ", strip=True),
                                                "https://www.prydwen.gg/wuthering-waves/banners", "2026-11-21T00:00:00Z")

        self.assertIsNotNone(snapshots)
        self.assertEqual(2, len(snapshots))
        self.assertEqual("Anna", snapshots[0]["title"])
        self.assertEqual("4.0", snapshots[0]["version"])
        self.assertEqual(1, snapshots[0]["phase"])
        self.assertEqual("TEASED", snapshots[0]["scheduleStatus"])

        self.assertEqual("April", snapshots[1]["title"])
        self.assertEqual("4.X", snapshots[1]["version"])
        self.assertIsNone(snapshots[1]["phase"])
        self.assertEqual("TEASED", snapshots[1]["scheduleStatus"])

    def test_game8_overview_scrapes_featured_signature_weapons(self):
        overview_url = "https://game8.co/games/Wuthering-Waves/archives/453303"
        now = "2026-10-11T09:04:41.579960Z"
        overview = BeautifulSoup(GAME8_OVERVIEW_HTML, "html.parser")

        with patch("aggregator.fandom_image", return_value="https://fandom.com/image.png"):
            snapshots = game8_banner_snapshot(
                {"id": "game8-banner-schedule"}, overview, overview.get_text(" ", strip=True), overview_url, now
            )

        self.assertIsNotNone(snapshots)
        upcoming = snapshots[1]
        self.assertEqual("Unspoken Rue, Spectrum Blaster, Freeze Frame", upcoming.get("weapon"))
        self.assertEqual("https://fandom.com/image.png", upcoming.get("weaponImages", {}).get("Unspoken Rue"))

    def test_prydwen_weapon_and_teased_resonator_fallbacks(self):
        soup = BeautifulSoup("""
            <h2>Upcoming Banners</h2>
            <h3>Patch 3.8 Expected Banners</h3>
            <div>
              <a href="https://www.prydwen.gg/wuthering-waves/characters/lily"><img src="/img/lily.webp" alt="Lily" /></a>
              <a href="https://www.prydwen.gg/wuthering-waves/weapons/lullaby"><img src="/img/lullaby.webp" alt="Lullaby" /></a>
            </div>
            <h2>Teased Banners</h2>
            <h3>Teased Resonators</h3>
            <div>
              <a href="https://www.prydwen.gg/wuthering-waves/characters/novan"><img src="/img/novan.webp" alt="Novan" /></a>
            </div>
        """, "html.parser")

        with patch("aggregator.fandom_image", return_value=None):
            snapshots = prydwen_banner_snapshot(soup, soup.get_text(" ", strip=True),
                                                "https://www.prydwen.gg/wuthering-waves/banners", "2026-10-11T00:00:00Z")

        self.assertIsNotNone(snapshots)
        # Upcoming banner weapon gets Prydwen fallback when Fandom is None
        upcoming = next(s for s in snapshots if s["scheduleStatus"] == "UPCOMING")
        self.assertEqual("https://www.prydwen.gg/img/lullaby.webp", upcoming["weaponImages"].get("Lullaby"))
        # Upcoming resonator stays Fandom-only (does not fallback to Prydwen)
        self.assertNotIn("Lily", upcoming.get("resonatorImages", {}))

        # Teased banner gets Prydwen fallback when Fandom is None
        teased = next(s for s in snapshots if s["scheduleStatus"] == "TEASED")
        self.assertEqual("https://www.prydwen.gg/img/novan.webp", teased["resonatorImages"].get("Novan"))

    def test_remove_stale_prydwen_rows_keeps_4x_teased_cards(self):
        rows = [
            {"snapshotType": "prydwen", "scheduleStatus": "CURRENT", "version": "4.0", "phase": 1, "title": "Anna"},
            {"snapshotType": "prydwen", "scheduleStatus": "TEASED", "version": "4.X", "phase": None, "title": "April"},
            {"snapshotType": "prydwen", "scheduleStatus": "TEASED", "version": "3.X", "phase": None, "title": "OldTease"},
            {"snapshotType": "prydwen", "scheduleStatus": "UPCOMING", "version": "3.8", "phase": 2, "title": "Stale"},
        ]
        kept = _remove_stale_prydwen_rows(rows, "4.0")
        titles = [r["title"] for r in kept]
        self.assertIn("Anna", titles)
        self.assertIn("April", titles)
        self.assertNotIn("OldTease", titles)
        self.assertNotIn("Stale", titles)

    def test_prydwen_dedupes_character_by_slug_and_prefers_visible_text(self):
        soup = BeautifulSoup("""
            <h2>Next Character Banners</h2>
            <h3>Patch 4.0 Phase 2</h3>
            <div data-banner-timer="true"
                 data-start-na="2027-01-14T15:00:00.000Z" data-end-na="2027-02-01T16:59:00.000Z"
                 data-start-eu="2027-01-14T09:00:00.000Z" data-end-eu="2027-02-01T10:59:00.000Z"
                 data-start-asia="2027-01-14T02:00:00.000Z" data-end-asia="2027-02-01T03:59:00.000Z"></div>
            <article class="banner-card">
              <a href="/wuthering-waves/characters/lucielle" aria-label="Open Lucille"></a>
              <a href="/wuthering-waves/characters/lucielle">Lucielle</a>
            </article>
            <article class="banner-card">
              <a href="/wuthering-waves/characters/qingxiao" aria-label="Open Qingxiao"></a>
              <a href="/wuthering-waves/characters/qingxiao">Qingxiao</a>
            </article>
            <article class="banner-card">
              <a href="/wuthering-waves/characters/denia" aria-label="Open Denia"></a>
              <a href="/wuthering-waves/characters/denia">Denia</a>
            </article>
        """, "html.parser")
        with patch("aggregator.fandom_image", return_value=None):
            snapshots = prydwen_banner_snapshot(
                soup, soup.get_text(" ", strip=True),
                "https://www.prydwen.gg/wuthering-waves/banners", "2026-12-22T09:00:00Z"
            )
        self.assertIsNotNone(snapshots)
        self.assertEqual(1, len(snapshots))
        self.assertEqual("Lucielle, Qingxiao, Denia", snapshots[0]["title"])

    def test_prydwen_extracts_explicit_signature_weapon_pairs(self):
        soup = BeautifulSoup("""
            <h2>Current Weapon Banners</h2>
            <div class="phase-summary"><h3>Patch 4.0 Phase 1</h3></div>
            <div>
              <article>
                <p class="banner-name">Starfield Calibrator</p>
                <p>Patch 4.0 Phase 1 Starfield Calibrator is Mornye's signature Weapon.</p>
              </article>
              <article>
                <p class="banner-name">Nightmare's Desire</p>
                <p>Patch 4.0 Phase 1 Nightmare's Desire is Anna’s signature Weapon.</p>
              </article>
            </div>
        """, "html.parser")
        weapons_by_vp, _, sig_pairs = _prydwen_weapon_banners(soup)
        self.assertEqual(["Starfield Calibrator", "Nightmare's Desire"], weapons_by_vp[("4.0", 1)])
        self.assertEqual("Mornye", next(k for k, v in sig_pairs.items() if v == "Starfield Calibrator"))
        self.assertEqual("Anna", next(k for k, v in sig_pairs.items() if v == "Nightmare's Desire"))

    def test_game8_date_span_handles_until_and_year_typo(self):
        html = """
        <p>Version 4.0 Details are Out</p>
        <h2>Current Banners in Wuthering Waves</h2>
        <h3>Phase 1 Banner Countdown and Schedule</h3>
        <table>
          <tr><td>Banner Schedule Duration</td></tr>
          <tr><td>December 22, 2026 to January 14, 2027</td></tr>
          <tr><td>America</td><td>22d 16h 0m 0s</td></tr>
          <tr><td>Europe</td><td>22d 10h 0m 0s</td></tr>
          <tr><td>Asia</td><td>22d 3h 0m 0s</td></tr>
          <tr><td>HMT / SEA</td><td>22d 3h 0m 0s</td></tr>
        </table>
        <h3>Phase 1 - Anna, Aemeath, Mornye</h3>
        <table>
          <tr><td>Character Banners</td><td>Featured Characters</td></tr>
          <tr><td>5★ Limited Rate-Up:</td><td>
            <a href="/games/Wuthering-Waves/archives/anna"><img alt="Anna Banner"/>Anna</a>
            <a href="/games/Wuthering-Waves/archives/aemeath"><img alt="Aemeath Banner"/>Aemeath</a>
            <a href="/games/Wuthering-Waves/archives/mornye"><img alt="Mornye Banner"/>Mornye</a>
            4★ Rate-Up: <a href="/games/Wuthering-Waves/archives/chixia">Chixia</a>
          </td></tr>
        </table>
        <h2>Next Banners in Wuthering Waves</h2>
        <h3>Phase 2 - Lucielle, Qingxiao, Denia</h3>
        <table>
          <tr><td>Character Banners</td><td>Featured Characters</td></tr>
          <tr><td>5★ Limited Rate-Up:</td><td>
            <a href="/games/Wuthering-Waves/archives/lucielle"><img alt="Lucielle Banner"/>Lucielle</a>
            <a href="/games/Wuthering-Waves/archives/qingxiao"><img alt="Qingxiao Banner"/>Qingxiao</a>
            <a href="/games/Wuthering-Waves/archives/denia"><img alt="Denia Banner"/>Denia</a>
          </td></tr>
        </table>
        <p>The banners will run from January 14, 2026 until February 1, 2027.</p>
        """
        soup = BeautifulSoup(html, "html.parser")
        with patch("aggregator.fandom_image", return_value=None):
            snapshots = game8_banner_snapshot(
                {"id": "game8-banner-schedule"}, soup, soup.get_text(" ", strip=True),
                "https://game8.co/games/Wuthering-Waves/archives/453303", "2026-12-22T09:00:00Z"
            )
        self.assertIsNotNone(snapshots)
        self.assertEqual(2, len(snapshots))
        upcoming = snapshots[1]
        self.assertEqual("Lucielle, Qingxiao, Denia", upcoming["title"])
        # 18-day span (Jan 14, 2027 -> Feb 1, 2027), NOT 383 days from 2026 typo
        self.assertEqual("2027-01-13T12:00:00Z", upcoming["serverTimes"]["SEA"]["startAt"])
        self.assertEqual("2027-01-31T12:00:00Z", upcoming["serverTimes"]["SEA"]["endAt"])

    def test_game8_current_section_appends_collab_table_after_main_phase(self):
        html = """
        <p>Version 4.0 Details are Out</p>
        <h2>Current Banners in Wuthering Waves</h2>
        <h3>Phase 1 Banner Countdown and Schedule</h3>
        <table>
          <tr><td>Banner Schedule Duration</td></tr>
          <tr><td>December 22, 2026 to January 14, 2027</td></tr>
          <tr><td>America</td><td>22d 16h 0m 0s</td></tr>
          <tr><td>Europe</td><td>22d 10h 0m 0s</td></tr>
          <tr><td>Asia</td><td>22d 3h 0m 0s</td></tr>
          <tr><td>HMT / SEA</td><td>22d 3h 0m 0s</td></tr>
        </table>
        <h3>Phase 1 - Anna, Aemeath, Mornye</h3>
        <table>
          <tr><td>Character Banners</td><td>Featured Characters</td></tr>
          <tr><td>5★ Limited Rate-Up:</td><td>
            <a href="/games/Wuthering-Waves/archives/anna"><img alt="Anna Banner"/>Anna</a>
            <a href="/games/Wuthering-Waves/archives/aemeath"><img alt="Aemeath Banner"/>Aemeath</a>
            <a href="/games/Wuthering-Waves/archives/mornye"><img alt="Mornye Banner"/>Mornye</a>
            4★ Rate-Up: <a href="/games/Wuthering-Waves/archives/chixia">Chixia</a>
          </td></tr>
          <tr><td>Weapon Banner</td><td>Featured Weapons</td></tr>
          <tr><td>Absolute Pulsation</td><td>5★ Limited Rate-Up: <a href="/w/1">Nightmare's Desire</a> <a href="/w/2">Everbright Polestar</a> <a href="/w/3">Starfield Calibrator</a> 4★ Rate-Up: <a href="/w/4">Discord</a></td></tr>
        </table>
        <h3>Final Cyberpunk Collab Rerun</h3>
        <table>
          <tr><td>Character Banners</td><td>Featured Characters</td></tr>
          <tr><td>5★ Limited Rate-Up:</td><td>
            <a href="/games/Wuthering-Waves/archives/lucy"><img alt="Lucy Banner"/>Lucy</a>
            <a href="/games/Wuthering-Waves/archives/rebecca"><img alt="Rebecca Banner"/>Rebecca</a>
            4★ Rate-Up: <a href="/games/Wuthering-Waves/archives/chixia">Chixia</a>
          </td></tr>
          <tr><td>Weapon Banner</td><td>Featured Weapons</td></tr>
          <tr><td>Absolute Pulsation</td><td>5★ Limited Rate-Up: <a href="/w/5">Spectral Trigger</a> <a href="/w/6">Skull Thrasher</a> 4★ Rate-Up: <a href="/w/4">Discord</a></td></tr>
        </table>
        <h2>Next Banners in Wuthering Waves</h2>
        <h3>Phase 2 - Lucielle, Qingxiao, Denia</h3>
        <table>
          <tr><td>Character Banners</td><td>Featured Characters</td></tr>
          <tr><td>5★ Limited Rate-Up:</td><td>
            <a href="/games/Wuthering-Waves/archives/lucielle"><img alt="Lucielle Banner"/>Lucielle</a>
          </td></tr>
        </table>
        <p>January 14, 2027 to February 1, 2027.</p>
        """
        soup = BeautifulSoup(html, "html.parser")
        with patch("aggregator.fandom_image", return_value=None):
            snapshots = game8_banner_snapshot(
                {"id": "game8-banner-schedule"}, soup, soup.get_text(" ", strip=True),
                "https://game8.co/games/Wuthering-Waves/archives/453303", "2026-12-22T09:00:00Z"
            )
        self.assertIsNotNone(snapshots)
        current = snapshots[0]
        self.assertEqual("Anna, Aemeath, Mornye, Lucy, Rebecca", current["title"])
        self.assertEqual(
            "Nightmare's Desire, Everbright Polestar, Starfield Calibrator, Spectral Trigger, Skull Thrasher",
            current["weapon"],
        )

    def test_harmonize_prefers_game8_order_and_names_over_prydwen_typo(self):
        complete_times = {
            server: {"startAt": "2027-01-14T02:00:00Z", "endAt": "2027-02-01T03:59:00Z"}
            for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")
        }
        game8_row = {
            "snapshotType": "game8",
            "scheduleStatus": "UPCOMING",
            "version": "4.0",
            "phase": 2,
            "title": "Lucielle, Qingxiao, Denia",
            "weapon": "Meow, Glint of Clouds, Forged Dwarf Star",
            "serverTimes": complete_times,
            "sourceLabel": "Game8 Banner Schedule",
            "sourceUrls": ["https://game8.co/games/Wuthering-Waves/archives/453303"],
            "confidence": 0.9,
        }
        prydwen_row = {
            "snapshotType": "prydwen",
            "scheduleStatus": "UPCOMING",
            "version": "4.0",
            "phase": 2,
            "title": "Lucille, Qingxiao, Denia",
            "weapon": "Glint of Clouds, Meow, Forged Dwarf Star",
            "serverTimes": {},
            "sourceLabel": "Prydwen Banner Overview",
            "sourceUrls": ["https://www.prydwen.gg/wuthering-waves/banners"],
            "confidence": 0.9,
        }
        merged = _harmonize_prydwen_rows([game8_row, prydwen_row], "4.0")
        prydwen_after = next(r for r in merged if r["snapshotType"] == "prydwen")
        self.assertEqual("Lucielle, Qingxiao, Denia", prydwen_after["title"])
        self.assertEqual("Meow, Glint of Clouds, Forged Dwarf Star", prydwen_after["weapon"])

    def test_remove_stale_prydwen_rows_keeps_future_major_wildcards(self):
        # Synthetic future major versions to verify wildcard filtering is not hardcoded to 4.X.
        rows = [
            {"snapshotType": "prydwen", "scheduleStatus": "TEASED", "version": "4.X", "title": "Old"},
            {"snapshotType": "prydwen", "scheduleStatus": "TEASED", "version": "5.X", "title": "CurrentMajor"},
            {"snapshotType": "prydwen", "scheduleStatus": "TEASED", "version": "6.X", "title": "NextMajor"},
        ]
        kept = _remove_stale_prydwen_rows(rows, "5.0")
        self.assertEqual(["CurrentMajor", "NextMajor"], [r["title"] for r in kept])

    def test_harmonize_unversioned_teased_uses_discovered_skip_version(self):
        # Synthetic version-skip fixture; production code derives versions dynamically.
        upcoming_skip = {
            "snapshotType": "game8",
            "scheduleStatus": "UPCOMING",
            "version": "6.0",
            "phase": 1,
            "title": "FutureHero",
            "serverTimes": {},
            "sourceLabel": "Game8 Banner Schedule",
            "sourceUrls": [],
        }
        teased_unversioned = {
            "snapshotType": "prydwen",
            "scheduleStatus": "TEASED",
            "version": None,
            "phase": None,
            "title": "TeasedHero",
            "sourceLabel": "Prydwen Banner Overview",
            "sourceUrls": [],
        }
        merged = _harmonize_prydwen_rows([upcoming_skip, teased_unversioned], "5.2")
        teased_after = next(r for r in merged if r["title"] == "TeasedHero")
        self.assertEqual("6.0", teased_after["version"])

    def test_harmonize_keeps_prydwen_explicit_times_over_game8_overview_math(self):
        # Synthetic schedule fixture verifying Option B timestamp precedence.
        game8_times = {
            server: {"startAt": "2027-01-14T01:59:00Z", "endAt": "2027-02-01T01:59:00Z"}
            for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")
        }
        prydwen_times = {
            server: {"startAt": "2027-01-14T02:00:00Z", "endAt": "2027-02-01T03:59:00Z"}
            for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")
        }
        game8_overview = {
            "snapshotType": "game8",
            "scheduleStatus": "UPCOMING",
            "version": "5.0",
            "phase": 2,
            "title": "Alpha, Beta",
            "weapon": "AlphaBlade, BetaStaff",
            "startAt": "2027-01-14T01:59:00Z",
            "endAt": "2027-02-01T01:59:00Z",
            "serverTimes": game8_times,
            "timingBasis": "Calculated from Game8 per-server countdowns and published calendar-day spans.",
            "sourceLabel": "Game8 Banner Schedule",
            "sourceUrls": ["https://game8.co/overview"],
            "confidence": 0.9,
        }
        prydwen_explicit = {
            "snapshotType": "prydwen",
            "scheduleStatus": "UPCOMING",
            "version": "5.0",
            "phase": 2,
            "title": "Alpha, Beta",
            "weapon": "BetaStaff, AlphaBlade",
            "startAt": "2027-01-14T02:00:00Z",
            "endAt": "2027-02-01T03:59:00Z",
            "serverTimes": prydwen_times,
            "sourceLabel": "Prydwen Banner Overview",
            "sourceUrls": ["https://www.prydwen.gg/wuthering-waves/banners"],
            "confidence": 0.9,
        }
        merged = _harmonize_prydwen_rows([game8_overview, prydwen_explicit], "5.0")
        prydwen_after = next(r for r in merged if r["snapshotType"] == "prydwen")
        self.assertEqual("Alpha, Beta", prydwen_after["title"])
        self.assertEqual("AlphaBlade, BetaStaff", prydwen_after["weapon"])
        self.assertEqual(prydwen_times, prydwen_after["serverTimes"])
        self.assertEqual("2027-01-14T02:00:00Z", prydwen_after["startAt"])
        self.assertEqual("2027-02-01T03:59:00Z", prydwen_after["endAt"])
        self.assertNotIn("timingBasis", prydwen_after)
        self.assertEqual("Game8 Banner Schedule + Prydwen Banner Overview", prydwen_after["sourceLabel"])

    def test_harmonize_prefers_game8_explicit_times_over_prydwen_explicit_times(self):
        # Synthetic schedule fixture verifying explicit Game8 article dates beat Prydwen.
        game8_times = {
            server: {"startAt": "2027-01-14T02:00:00Z", "endAt": "2027-02-01T03:59:00Z"}
            for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")
        }
        prydwen_times = {
            server: {"startAt": "2027-01-14T02:30:00Z", "endAt": "2027-02-01T03:30:00Z"}
            for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")
        }
        game8_explicit = {
            "snapshotType": "game8",
            "scheduleStatus": "UPCOMING",
            "version": "5.0",
            "phase": 2,
            "title": "Alpha, Beta",
            "startAt": "2027-01-14T02:00:00Z",
            "endAt": "2027-02-01T03:59:00Z",
            "serverTimes": game8_times,
            "sourceLabel": "Game8 Banner Schedule",
            "sourceUrls": ["https://game8.co/article"],
            "confidence": 0.9,
        }
        prydwen_explicit = {
            "snapshotType": "prydwen",
            "scheduleStatus": "UPCOMING",
            "version": "5.0",
            "phase": 2,
            "title": "Alpha, Beta",
            "startAt": "2027-01-14T02:30:00Z",
            "endAt": "2027-02-01T03:30:00Z",
            "serverTimes": prydwen_times,
            "timingBasis": "stale",
            "sourceLabel": "Prydwen Banner Overview",
            "sourceUrls": ["https://www.prydwen.gg/wuthering-waves/banners"],
            "confidence": 0.9,
        }
        merged = _harmonize_prydwen_rows([game8_explicit, prydwen_explicit], "5.0")
        prydwen_after = next(r for r in merged if r["snapshotType"] == "prydwen")
        self.assertEqual(game8_times, prydwen_after["serverTimes"])
        self.assertEqual("2027-01-14T02:00:00Z", prydwen_after["startAt"])
        self.assertEqual("2027-02-01T03:59:00Z", prydwen_after["endAt"])
        self.assertNotIn("timingBasis", prydwen_after)

    def test_harmonize_uses_game8_overview_math_when_prydwen_times_incomplete(self):
        # Synthetic schedule fixture verifying overview math remains a fallback.
        game8_times = {
            server: {"startAt": "2027-01-14T01:59:00Z", "endAt": "2027-02-01T01:59:00Z"}
            for server in ("AMERICA", "EUROPE", "ASIA", "HMT", "SEA")
        }
        basis = "Calculated from Game8 per-server countdowns and published calendar-day spans."
        game8_overview = {
            "snapshotType": "game8",
            "scheduleStatus": "UPCOMING",
            "version": "5.0",
            "phase": 2,
            "title": "Alpha, Beta",
            "startAt": "2027-01-14T01:59:00Z",
            "endAt": "2027-02-01T01:59:00Z",
            "serverTimes": game8_times,
            "timingBasis": basis,
            "sourceLabel": "Game8 Banner Schedule",
            "sourceUrls": ["https://game8.co/overview"],
            "confidence": 0.9,
        }
        prydwen_incomplete = {
            "snapshotType": "prydwen",
            "scheduleStatus": "UPCOMING",
            "version": "5.0",
            "phase": 2,
            "title": "Alpha, Beta",
            "serverTimes": {
                "AMERICA": {"startAt": "2027-01-14T02:00:00Z", "endAt": "2027-02-01T03:59:00Z"}
            },
            "sourceLabel": "Prydwen Banner Overview",
            "sourceUrls": ["https://www.prydwen.gg/wuthering-waves/banners"],
            "confidence": 0.9,
        }
        merged = _harmonize_prydwen_rows([game8_overview, prydwen_incomplete], "5.0")
        prydwen_after = next(r for r in merged if r["snapshotType"] == "prydwen")
        self.assertEqual(game8_times, prydwen_after["serverTimes"])
        self.assertEqual(basis, prydwen_after["timingBasis"])


if __name__ == "__main__":
    unittest.main()
