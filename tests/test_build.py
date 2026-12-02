from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build import build, illustration_svg, load_stories, parse_story  # noqa: E402


class StoryBuildTests(unittest.TestCase):
    def test_examples_parse_with_required_content(self):
        stories = load_stories()
        self.assertGreaterEqual(len(stories), 2)
        for story in stories:
            self.assertTrue(story.title)
            self.assertTrue(story.author)
            self.assertTrue(story.summary)
            self.assertGreaterEqual(len(story.paragraphs), 1)
            self.assertGreaterEqual(story.reading_time, 1)

    def test_every_illustration_has_accessible_label(self):
        svg = illustration_svg("garden", 'A "friendly" garden')
        self.assertIn('role="img"', svg)
        self.assertIn('aria-label="A &quot;friendly&quot; garden"', svg)

    def test_summary_is_optional_and_derived_from_story(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "short.txt"
            path.write_text(
                "Title: Short\nAuthor: Dilan\nIllustration: star\n\n"
                "First line.\nSecond line. " + "word " * 40,
                encoding="utf-8",
            )
            story = parse_story(path)
            self.assertTrue(story.summary.startswith("First line. Second line."))
            self.assertTrue(story.summary.endswith("…"))
            self.assertLessEqual(len(story.summary), 141)

    def test_parser_rejects_missing_body(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "invalid.txt"
            path.write_text(
                "Title: Incomplete\nAuthor: Dilan\nIllustration: star",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "no story body"):
                parse_story(path)

    def test_build_generates_catalogue_story_pages_and_assets(self):
        output = Path(tempfile.mkdtemp(dir=ROOT))
        try:
            stories = build(output)
            self.assertTrue((output / "index.html").is_file())
            self.assertTrue((output / "assets" / "styles.css").is_file())
            self.assertTrue((output / "staticwebapp.config.json").is_file())
            catalogue = (output / "index.html").read_text(encoding="utf-8")
            for story in stories:
                page = output / "stories" / f"{story.slug}.html"
                self.assertTrue(page.is_file())
                self.assertIn(story.title, catalogue)
                story_html = page.read_text(encoding="utf-8")
                self.assertIn("<article>", story_html)
                self.assertIn('role="img"', story_html)
                self.assertIn('data-story-slug="', story_html)
                self.assertIn('data-reaction="thumbsUp"', story_html)
                self.assertIn('data-reaction="heart"', story_html)
                self.assertNotIn("{{", story_html)
        finally:
            shutil.rmtree(output, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

