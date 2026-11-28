"""Tests for the public-sits-only RSS feed."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_sits_feed", ROOT / "scripts/build_sits_feed.py")
feed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(feed)


class SitFeedTests(unittest.TestCase):
    def test_footnotes_follow_reference_order_and_keep_bibliography(self):
        html = feed.markdown_to_html("A[^b] and B[^a].\n\n[^a]: First source, p. 2.\n[^b]: Second *source*, p. 9.")
        self.assertIn('href="#note-1"', html)
        self.assertLess(html.index('id="note-1"><p>Second'), html.index('id="note-2"><p>First'))
        self.assertIn('<em>source</em>, p. 9.', html)
        self.assertNotIn('[^', html)

    def test_repeated_references_have_one_definition_and_distinct_backlinks(self):
        html = feed.markdown_to_html("A[^x], again[^x].\n\n[^x]: Source.")
        self.assertEqual(html.count('<li id="note-1">'), 1)
        for n in (1, 2):
            self.assertIn(f'id="note-ref-1-{n}"', html)
            self.assertIn(f'href="#note-ref-1-{n}"', html)

    def test_missing_and_unreferenced_definitions_remain_readable(self):
        html = feed.markdown_to_html("A[^lost].\n\n[^unused]: Bibliography retained.")
        self.assertIn('Missing footnote definition: lost.', html)
        self.assertIn('Bibliography retained.', html)
        self.assertNotIn('[^', html)

    def test_multiline_definition_and_duplicate_definition(self):
        html = feed.markdown_to_html("Claim[^a].\n\n[^a]: Source\n    continued.\n\n    Further qualification.\n\nBody continues.")
        self.assertIn('<p>Source continued.</p><p>Further qualification.</p>', html)
        self.assertIn('<p>Body continues.</p>', html)
        with self.assertRaisesRegex(ValueError, 'Duplicate footnote'):
            feed.markdown_to_html('[^a]: One\n[^a]: Two')

    def test_footnote_rendering_escapes_html_and_unsafe_links(self):
        html = feed.markdown_to_html('Claim[^a].\n\n[^a]: <script>alert(1)</script> [unsafe](javascript:alert) [file](file:///private/a) [safe](https://example.org/source?q=1&x=2) [concept](../concepts/Husserl.md)')
        self.assertNotIn('<script>', html)
        self.assertNotIn('javascript:', html)
        self.assertNotIn('file://', html)
        self.assertIn('https://example.org/source?q=1&amp;x=2', html)
        self.assertIn('/concepts/Husserl.md', html)
        class Links(HTMLParser):
            def handle_starttag(self, tag, attrs):
                for key, value in attrs:
                    if key == 'href':
                        assert value.startswith(('https://', 'http://', '#')), value
                    assert not key.startswith('on'), key
        Links().feed(html)

    def test_note_tokens_in_safe_urls_cannot_become_markup(self):
        html = feed.markdown_to_html('FEEDNOTEPLACEHOLDER0END Claim[^a] [link](https://example.org/FEEDNOTEPLACEHOLDER0END).\n\n[^a]: Source.')
        self.assertIn('href="https://example.org/FEEDNOTEPLACEHOLDER0END"', html)
        self.assertEqual(html.count('<sup '), 1)

    def test_existing_dates_and_october16_content_are_preserved(self):
        index = '## All sits\n- [[2026-10-16 - Coast|October 16: Coast]]\n'
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            self.make_sit(d, '2026-10-16', 'Coast', 'Description.')
            p = d / '2026-10-16 - Coast.md'
            p.write_text(p.read_text() + '\n*Photograph available on the [illustrated field-notes site](https://ecologicalintentionality.org/sits/2026-10-16).*\n')
            old = ET.fromstring(feed.build_xml(index, d))
            item = old.find('./channel/item')
            item.find('pubDate').text = 'Fri, 16 Oct 2026 00:00:00 GMT'
            encoded = item.find(f'{{{feed.CONTENT}}}encoded')
            encoded.text = encoded.text.replace('https://ecologicalintentionality.org/sits/2026-10-16', 'https://ecologicalintentionality.org/')
            rebuilt = ET.fromstring(feed.build_xml(index, d, ET.tostring(old))).find('./channel/item')
            self.assertEqual(rebuilt.findtext('pubDate'), item.findtext('pubDate'))
            self.assertEqual(rebuilt.findtext(f'{{{feed.CONTENT}}}encoded'), encoded.text)
            self.assertEqual(rebuilt.findtext('guid'), item.findtext('guid'))

    def test_future_nominal_dates_are_local_noon_in_summer_and_winter(self):
        for day in ('2026-07-01', '2026-12-01'):
            with TemporaryDirectory() as tmp:
                d = Path(tmp)
                self.make_sit(d, day, 'Day', 'Description.')
                item = ET.fromstring(feed.build_xml(f'## All sits\n- [[{day} - Day|Day]]\n', d)).find('./channel/item')
                local = parsedate_to_datetime(item.findtext('pubDate')).astimezone(ZoneInfo('America/New_York'))
                self.assertEqual(local.date().isoformat(), day)
                self.assertEqual(local.hour, 12)

    def test_duplicate_dates_fail_instead_of_selecting_a_stale_copy(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            self.make_sit(d, '2026-10-16', 'Canonical', 'Description.')
            self.make_sit(d, '2026-10-16', 'Stale', 'Description.')
            with self.assertRaisesRegex(ValueError, 'Duplicate exported sit date'):
                feed.public_metadata(d)

    def make_sit(self, directory, date, name, description):
        p = directory / f"{date} - {name}.md"
        p.write_text(
            f"---\ndate: {date}\ndescription: {description}\nstatus: draft\n---\n"
            "## Field Notes\nA public observation that belongs in the full text.\n\n"
            "## Reflection\nA thoughtful distinction.\n",
            encoding="utf-8"
        )

    def test_only_curated_index_sits_become_entries(self):
        home = (
            "## Recent sits\n"
            "- [[Public/Tracking/Sits/2026-10-21 - A Shared Morning|October 21, 2026: A Shared Morning]]\n"
            "- [October 16, 2026: No Line on the Horizon](https://ecologicalintentionality.org/sits/2026-10-16)\n"
            "## Threads\n"
            "- [[2026-10-17 - Excluded|Not a sit index entry]]\n"
        )
        with TemporaryDirectory() as temp:
            d = Path(temp)
            self.make_sit(d, "2026-10-21", "A Shared Morning", "A short day beside the walnut.")
            self.make_sit(d, "2026-10-16", "No Line on the Horizon", "A coastal sit.")
            self.make_sit(d, "2026-10-17", "Unindexed Note", "Not published.")
            xml = feed.build_xml(home, d).decode()
        root = ET.fromstring(xml)
        items = root.findall("./channel/item")
        self.assertEqual(len(items), 2)
        self.assertEqual([x.findtext("title") for x in items], ["A Shared Morning", "No Line on the Horizon"])
        self.assertEqual(items[0].findtext("guid"), "https://ecologicalintentionality.org/sits/2026-10-21")
        self.assertEqual(items[0].findtext("description"), "A short day beside the walnut.")
        encoded = items[0].findtext(f"{{{feed.CONTENT}}}encoded")
        self.assertIn("<h3>Field Notes</h3>", encoded)
        self.assertIn("A public observation that belongs in the full text.", encoded)
        self.assertIn("<h3>Reflection</h3>", encoded)
        self.assertNotIn("status: draft", xml)
        self.assertNotIn("2026-10-17", xml)
        self.assertNotIn("Public/Tracking", xml)

    def test_existing_sit_edits_do_not_create_new_feed_items(self):
        home = "## Recent sits\n- [[2026-10-21 - A Shared Morning|October 21, 2026: A Shared Morning]]\n"
        with TemporaryDirectory() as temp:
            d = Path(temp)
            self.make_sit(d, "2026-10-21", "A Shared Morning", "Brief description.")
            first = ET.fromstring(feed.build_xml(home, d)).find("./channel/item")
            self.make_sit(d, "2026-10-21", "A Shared Morning", "Revised description.")
            second = ET.fromstring(feed.build_xml(home, d)).find("./channel/item")
            self.assertEqual(first.findtext("guid"), second.findtext("guid"))
            self.assertEqual(first.findtext("pubDate"), second.findtext("pubDate"))
            self.assertEqual(second.findtext("description"), "Revised description.")

    def test_html_escapes_raw_markup_and_restricts_links(self):
        markdown = (
            "---\ndate: 2026-10-21\ndescription: Shown only in preview.\n---\n"
            "## Research Connection\n"
            "A **strong** idea, and *a tentative* claim. "
            "[Husserl](../concepts/Husserl.md) "
            "[website](https://ecologicalintentionality.org/) "
            "[private](../private/something.md) "
            "<script>alert('bad')</script>\n\n"
            "> What do I actually know?\n\n"
            "- Observation\n- Inference\n\n"
            "![secret](file:///Users/test/private.png)\n"
        )
        rendered = feed.markdown_to_html(markdown)
        self.assertIn("<h3>Research Connection</h3>", rendered)
        self.assertIn("<strong>strong</strong>", rendered)
        self.assertIn("<em>a tentative</em>", rendered)
        self.assertIn("<blockquote>", rendered)
        self.assertIn("<ul>", rendered)
        self.assertIn("github.com/samharrelson/ecological-intentionality-research/blob/main/concepts/Husserl.md", rendered)
        self.assertIn('href="https://ecologicalintentionality.org/"', rendered)
        self.assertNotIn("../private", rendered)
        self.assertNotIn("file://", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertNotIn("status: draft", rendered)

    def test_index_requires_matching_exported_public_sit(self):
        home = "## Recent sits\n- [[2026-10-22 - Missing|October 22, 2026: Missing]]\n"
        with TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "2026-10-22"):
                feed.build_xml(home, Path(temp))

    def test_archive_preferred_over_short_home_preserves_complete_feed(self):
        november = [
            f"- [[Public/Tracking/Sits/2026-11-{day} - A Sit|November {day}, 2026: A Sit]]\n"
            for day in (24, 23, 22)
        ]
        october = "- [October 16, 2026: A Coastal Sit](https://ecologicalintentionality.org/sits/2026-10-16)\n"
        old_home = "## Recent sits\n" + "".join(november) + october
        archive = "## All sits\n\n### November 2026\n" + "".join(november) + "\n### October 2026\n" + october
        with TemporaryDirectory() as temp:
            vault = Path(temp) / "vault"
            public = vault / "Public/Tracking"
            public.mkdir(parents=True)
            (public / "Home.md").write_text("## Recent sits\n" + "".join(november), encoding="utf-8")
            (public / "Field Notes.md").write_text(archive, encoding="utf-8")
            notes = Path(temp) / "field-notes"
            notes.mkdir()
            for day in (24, 23, 22):
                self.make_sit(notes, f"2026-11-{day}", "A Sit", "A public sit.")
            self.make_sit(notes, "2026-10-16", "A Coastal Sit", "A coastal sit.")
            actual = feed.build_xml(feed.read_public_index(vault), notes)
            self.assertEqual(len(ET.fromstring(actual).findall("./channel/item")), 4)
            self.assertEqual(actual, feed.build_xml(old_home, notes))

    def test_home_fallback_when_archive_is_absent(self):
        home = "## Recent sits\n- [[2026-10-21 - A Shared Morning|October 21, 2026: A Shared Morning]]\n"
        with TemporaryDirectory() as temp:
            vault = Path(temp)
            public = vault / "Public/Tracking"
            public.mkdir(parents=True)
            (public / "Home.md").write_text(home, encoding="utf-8")
            self.assertEqual(feed.curated_sits(feed.read_public_index(vault)), [("2026-10-21", "A Shared Morning")])

    def test_existing_invalid_archive_never_falls_back_to_home(self):
        home = "## Recent sits\n- [[2026-10-21 - A Shared Morning|October 21, 2026: A Shared Morning]]\n"
        invalid_archives = (
            "",
            "## Unrelated section\n- [[2026-10-21 - A Shared Morning|October 21, 2026: A Shared Morning]]\n",
            "## All sits\nNo published sits listed.\n",
            "## All sits\n- [[Private/2026-10-21 - A Private Sit|October 21, 2026: Private]]\n",
        )
        with TemporaryDirectory() as temp:
            vault = Path(temp)
            public = vault / "Public/Tracking"
            public.mkdir(parents=True)
            (public / "Home.md").write_text(home, encoding="utf-8")
            for archive in invalid_archives:
                with self.subTest(archive=archive):
                    (public / "Field Notes.md").write_text(archive, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        feed.curated_sits(feed.read_public_index(vault))

    def test_partial_migration_cannot_overwrite_existing_feed_history(self):
        links = [
            f"- [[2026-11-{day} - A Sit|November {day}, 2026: A Sit]]\n"
            for day in (24, 23, 22, 21)
        ]
        with TemporaryDirectory() as temp:
            vault = Path(temp) / "vault"
            public = vault / "Public/Tracking"
            public.mkdir(parents=True)
            # Home has already been shortened, but the archive has not arrived.
            (public / "Home.md").write_text("## Recent sits\n" + "".join(links[:3]), encoding="utf-8")
            repo = Path(temp) / "repo"
            notes = repo / "field-notes"
            notes.mkdir(parents=True)
            for day in (24, 23, 22, 21):
                self.make_sit(notes, f"2026-11-{day}", "A Sit", "A public sit.")
            dest = repo / "docs/sits.xml"
            dest.parent.mkdir()
            old = feed.build_xml("## Recent sits\n" + "".join(links), notes)
            dest.write_bytes(old)
            with patch("sys.argv", ["build_sits_feed.py", "--vault", str(vault), "--repo", str(repo), "--apply"]):
                with self.assertRaisesRegex(ValueError, "Feed would remove existing sits"):
                    feed.main()
            self.assertEqual(dest.read_bytes(), old)


if __name__ == "__main__":
    unittest.main()
