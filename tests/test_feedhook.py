import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import feedhook

FIX = pathlib.Path(__file__).parent / "fixtures"


class ParseTests(unittest.TestCase):
    def test_rss(self):
        items = feedhook.parse((FIX / "rss.xml").read_bytes())
        self.assertEqual([i["title"] for i in items], ["Older post", "Newer post"])
        self.assertEqual(items[1]["image"], "https://example.com/new.jpg")
        self.assertEqual(items[0]["date"].year, 2026)

    def test_atom(self):
        (item,) = feedhook.parse((FIX / "atom.xml").read_bytes())
        self.assertEqual(item["link"], "https://example.com/releases/v1.2.3")
        self.assertEqual(item["image"], "https://example.com/shot.png")

    def test_clean_strips_html_and_cuts(self):
        self.assertEqual(feedhook.clean("<p>Hello <b>world</b></p>"), "Hello world")
        self.assertTrue(feedhook.clean("word " * 100, 20).endswith("…"))

    def test_embed_drops_empty_fields(self):
        item = {"title": "T", "link": "", "summary": "", "date": None, "image": ""}
        embed = feedhook.build_embed({"name": "F", "url": "u", "images": False}, item)
        self.assertNotIn("url", embed)
        self.assertNotIn("description", embed)
        self.assertNotIn("image", embed)


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "seen.json")
        feeds = os.path.join(self.tmp.name, "feeds.json")
        json.dump([{"name": "S", "url": "https://x/rss", "images": False}], open(feeds, "w"))
        self.patches = [
            mock.patch.object(feedhook, "STATE_FILE", self.state),
            mock.patch.object(feedhook, "FEEDS_FILE", feeds),
            mock.patch.object(feedhook, "fetch", return_value=(FIX / "rss.xml").read_bytes()),
            mock.patch.object(feedhook.time, "sleep"),
        ]
        for p in self.patches:
            p.start()
        self.post = mock.patch.object(feedhook, "post", return_value=True).start()

    def tearDown(self):
        mock.patch.stopall()
        self.tmp.cleanup()

    def test_first_run_posts_nothing_then_only_new(self):
        feedhook.run("hook")
        self.post.assert_not_called()
        feedhook.run("hook")
        self.post.assert_not_called()  # nothing new since

    def test_new_item_is_posted_once(self):
        json.dump([], open(self.state, "w"))  # existing but empty state
        feedhook.run("hook")
        self.assertEqual(self.post.call_count, 2)
        feedhook.run("hook")
        self.assertEqual(self.post.call_count, 2)

    def test_preview_posts_newest_only(self):
        with mock.patch.dict(os.environ, {"FEEDHOOK_PREVIEW": "1"}):
            feedhook.run("hook")
        self.assertEqual(self.post.call_count, 1)
        self.assertEqual(self.post.call_args[0][1]["title"], "Newer post")


if __name__ == "__main__":
    unittest.main()
