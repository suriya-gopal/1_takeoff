"""Landmark photos are listed in the destination guide. The AI's text chunks must not change because of them."""

import re
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from .ai.retrieval import GUIDES_PATH, guide_photos, load_chunks

BLOCK = ("![Cloud Gate in Millennium Park, Chicago](../../static/trips/img/cities/chicago-1.webp)\n"
         "Photo: Doe, Jane, CC BY-SA 4.0, https://commons.wikimedia.org/wiki/File:Cloud_Gate,_Chicago.jpg")


class GuidePhotoTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        # The real guide without any photos, and the same guide with one photo under every city heading.
        text = re.sub(r"\n\n!\[.*\n.*", "", GUIDES_PATH.read_text(encoding="utf-8"))
        self.plain = Path(folder.name) / "plain.md"
        self.plain.write_text(text, encoding="utf-8")
        self.pictured = Path(folder.name) / "pictured.md"
        self.pictured.write_text(re.sub(r"^(## .+)$", lambda m: f"{m.group(1)}\n\n{BLOCK}", text, flags=re.M),
                                 encoding="utf-8")

    def test_chunks_are_the_same_with_and_without_photos(self):
        for max_words in (0, 60):
            self.assertEqual(load_chunks(self.pictured, max_words), load_chunks(self.plain, max_words))

    def test_each_city_gets_its_photo_with_the_credit_split_up(self):
        photos = guide_photos(self.pictured)
        self.assertEqual(len(photos), 40)
        self.assertEqual(photos["Chicago, United States"], [{
            "file": "chicago-1.webp",
            "alt": "Cloud Gate in Millennium Park, Chicago",
            "author": "Doe, Jane",   # an author's own comma stays with the author
            "license": "CC BY-SA 4.0",
            "source": "https://commons.wikimedia.org/wiki/File:Cloud_Gate,_Chicago.jpg",
        }])

    def test_a_guide_without_photos_has_none(self):
        self.assertEqual(guide_photos(self.plain), {})

    def test_every_photo_in_the_real_guide_has_a_credit_and_a_file(self):
        written = len(re.findall(r"^!\[", GUIDES_PATH.read_text(encoding="utf-8"), re.M))
        photos = [p for listed in guide_photos().values() for p in listed]
        self.assertEqual(len(photos), written)  # a badly written credit line would drop its photo
        folder = GUIDES_PATH.parents[2] / "static/trips/img/cities"
        for photo in photos:
            self.assertTrue((folder / photo["file"]).is_file(), photo["file"])
            self.assertLess((folder / photo["file"]).stat().st_size, 200_000, photo["file"])
