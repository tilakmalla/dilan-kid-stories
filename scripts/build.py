#!/usr/bin/env python3
"""Compile Dilan's text stories into a deterministic, dependency-free website."""

from __future__ import annotations

import argparse
import html
import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
STORIES_DIR = ROOT / "stories"
TEMPLATES_DIR = ROOT / "templates"
SRC_DIR = ROOT / "src"
DEFAULT_OUTPUT = ROOT / "dist"
REQUIRED_METADATA = {"title", "author", "summary", "illustration"}


@dataclass(frozen=True)
class Story:
    source: Path
    slug: str
    title: str
    author: str
    summary: str
    illustration: str
    paragraphs: tuple[str, ...]

    @property
    def reading_time(self) -> int:
        words = sum(len(re.findall(r"\b[\w’'-]+\b", paragraph)) for paragraph in self.paragraphs)
        return max(1, math.ceil(words / 180))


def slugify(filename: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", filename.lower()).strip("-")
    if not slug or slug in {".", ".."}:
        raise ValueError(f"Story filename cannot be converted to a safe slug: {filename!r}")
    return slug


def parse_story(path: Path) -> Story:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Story is empty: {path.name}")

    blocks = re.split(r"\n\s*\n", text, maxsplit=1)
    raw_metadata = blocks[0]
    raw_body = blocks[1] if len(blocks) == 2 else ""
    metadata: dict[str, str] = {}
    for line in raw_metadata.splitlines():
        if ":" not in line:
            raise ValueError(f"Malformed metadata in {path.name}: {line!r}")
        key, value = line.split(":", 1)
        metadata[key.strip().lower()] = value.strip()

    missing = sorted(REQUIRED_METADATA - metadata.keys())
    if missing:
        raise ValueError(f"{path.name} is missing metadata: {', '.join(missing)}")
    paragraphs = tuple(part.strip() for part in re.split(r"\n\s*\n", raw_body) if part.strip())
    if not paragraphs:
        raise ValueError(f"{path.name} has no story body")

    return Story(
        source=path,
        slug=slugify(path.stem),
        title=metadata["title"],
        author=metadata["author"],
        summary=metadata["summary"],
        illustration=metadata["illustration"].lower(),
        paragraphs=paragraphs,
    )


def load_stories(directory: Path = STORIES_DIR) -> list[Story]:
    stories = [parse_story(path) for path in sorted(directory.glob("*.txt"))]
    if not stories:
        raise ValueError(f"No .txt stories found in {directory}")
    slugs = [story.slug for story in stories]
    if len(slugs) != len(set(slugs)):
        raise ValueError("Story filenames must produce unique URL slugs")
    return stories


def illustration_svg(kind: str, label: str) -> str:
    safe_label = html.escape(label, quote=True)
    drawings = {
        "moon": """
          <circle cx=\"66\" cy=\"54\" r=\"31\" fill=\"#ffd66b\"/>
          <circle cx=\"78\" cy=\"45\" r=\"28\" fill=\"#eee6ff\"/>
          <path d=\"M24 82c7-18 30-26 42-10 9-12 34-9 40 11H24Z\" fill=\"#78a9c9\"/>
          <g fill=\"#ff8178\"><circle cx=\"28\" cy=\"26\" r=\"4\"/><path d=\"m103 25 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z\"/></g>
          <path d=\"M54 69c0-13 7-20 16-20s16 7 16 20v27H54Z\" fill=\"#694b78\"/>
          <circle cx=\"64\" cy=\"68\" r=\"3\" fill=\"#fff\"/><circle cx=\"76\" cy=\"68\" r=\"3\" fill=\"#fff\"/>
        """,
        "rocket": """
          <path d=\"M56 91c-11 8-19 4-20-7 8-2 14-1 20 7Z\" fill=\"#ff8178\"/>
          <path d=\"M60 96c-5 15 2 19 11 3-5-2-7-3-11-3Z\" fill=\"#ffd66b\"/>
          <path d=\"M53 74 35 92l-1-27 16-14Z\" fill=\"#5ea4cf\"/>
          <path d=\"m76 74 18 18 1-27-16-14Z\" fill=\"#5ea4cf\"/>
          <path d=\"M64 18c-15 19-22 45-10 67h20c12-22 5-48-10-67Z\" fill=\"#fff\" stroke=\"#26334a\" stroke-width=\"4\"/>
          <circle cx=\"64\" cy=\"49\" r=\"10\" fill=\"#7ed5d0\" stroke=\"#26334a\" stroke-width=\"4\"/>
          <path d=\"M64 18c-5 7-9 14-12 22h24c-3-8-7-15-12-22Z\" fill=\"#ff8178\"/>
          <g fill=\"#ffd66b\"><path d=\"m22 24 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z\"/><circle cx=\"107\" cy=\"46\" r=\"4\"/></g>
        """,
        "garden": """
          <path d=\"M17 94c20-8 32-8 47 0 16-8 31-8 47 0v20H17Z\" fill=\"#77c68f\"/>
          <path d=\"M64 94V48\" stroke=\"#2f8067\" stroke-width=\"7\" stroke-linecap=\"round\"/>
          <path d=\"M64 66c-23 3-29-10-27-23 17-3 28 4 27 23Zm0 10c22 1 29-12 26-24-17-2-27 6-26 24Z\" fill=\"#7ed5a3\"/>
          <circle cx=\"64\" cy=\"38\" r=\"19\" fill=\"#ff8178\"/>
          <circle cx=\"64\" cy=\"38\" r=\"7\" fill=\"#ffd66b\"/>
          <circle cx=\"29\" cy=\"26\" r=\"4\" fill=\"#ffd66b\"/><circle cx=\"102\" cy=\"35\" r=\"4\" fill=\"#ffd66b\"/>
        """,
        "star": """
          <path d=\"m64 16 14 29 32 5-23 23 6 32-29-15-29 15 6-32-23-23 32-5Z\" fill=\"#ffd66b\" stroke=\"#26334a\" stroke-width=\"4\" stroke-linejoin=\"round\"/>
          <circle cx=\"53\" cy=\"57\" r=\"4\" fill=\"#26334a\"/><circle cx=\"75\" cy=\"57\" r=\"4\" fill=\"#26334a\"/>
          <path d=\"M55 70q9 9 18 0\" fill=\"none\" stroke=\"#26334a\" stroke-width=\"4\" stroke-linecap=\"round\"/>
          <g fill=\"#ff8178\"><circle cx=\"21\" cy=\"36\" r=\"4\"/><circle cx=\"108\" cy=\"91\" r=\"5\"/></g>
        """,
    }
    drawing = drawings.get(kind, drawings["star"])
    return (
        f'<svg viewBox="0 0 128 128" role="img" aria-label="{safe_label}" '
        f'xmlns="http://www.w3.org/2000/svg">{drawing}</svg>'
    )


def hero_svg() -> str:
    return """<svg viewBox="0 0 220 220" role="img" aria-label="An open book with stars floating above it" xmlns="http://www.w3.org/2000/svg">
      <path d="M30 92q41-20 80 10 39-30 80-10v86q-42-19-80 9-38-28-80-9Z" fill="#fff" stroke="#26334a" stroke-width="7" stroke-linejoin="round"/>
      <path d="M110 102v85M48 115q29-7 50 7M48 139q29-7 50 7M122 122q21-14 50-7M122 146q21-14 50-7" fill="none" stroke="#78a9c9" stroke-width="5" stroke-linecap="round"/>
      <path d="m108 26 8 17 18 3-13 13 3 19-16-9-16 9 3-19-13-13 18-3Z" fill="#ffd66b" stroke="#26334a" stroke-width="4"/>
      <circle class="sparkle" cx="47" cy="59" r="7"/><circle class="sparkle" cx="174" cy="65" r="7"/>
    </svg>"""


def render(template: str, **values: str) -> str:
    output = template
    for key, value in values.items():
        output = output.replace("{{" + key + "}}", value)
    unresolved = re.findall(r"{{[^}]+}}", output)
    if unresolved:
        raise ValueError(f"Unresolved template tokens: {', '.join(sorted(set(unresolved)))}")
    return output


def build(output_dir: Path = DEFAULT_OUTPUT) -> list[Story]:
    stories = load_stories()
    output_dir = output_dir.resolve()
    if output_dir == ROOT or ROOT not in output_dir.parents:
        raise ValueError("Build output must be a child of the project directory")
    if output_dir.exists():
        shutil.rmtree(output_dir)
    (output_dir / "assets").mkdir(parents=True)
    (output_dir / "stories").mkdir()

    base = (TEMPLATES_DIR / "base.html").read_text(encoding="utf-8")
    home_template = (TEMPLATES_DIR / "home.html").read_text(encoding="utf-8")
    story_template = (TEMPLATES_DIR / "story.html").read_text(encoding="utf-8")

    cards: list[str] = []
    for story in stories:
        art = illustration_svg(story.illustration, f"Illustration for {story.title}")
        cards.append(
            '<article class="story-card">'
            f'<div class="card-art">{art}</div>'
            f"<h3>{html.escape(story.title)}</h3>"
            f"<p>{html.escape(story.summary)}</p>"
            f'<a class="read-link" href="stories/{story.slug}.html">Read story</a>'
            "</article>"
        )
        body = "\n".join(f"<p>{html.escape(paragraph)}</p>" for paragraph in story.paragraphs)
        story_main = render(
            story_template,
            illustration=art,
            story_title=html.escape(story.title),
            author=html.escape(story.author),
            reading_time=str(story.reading_time),
            story_body=body,
            story_slug=story.slug,
        )
        page = render(
            base,
            title=f"{html.escape(story.title)} | Dilan Stories",
            description=html.escape(story.summary, quote=True),
            root="..",
            main=story_main,
        )
        (output_dir / "stories" / f"{story.slug}.html").write_text(page, encoding="utf-8")

    home_main = render(
        home_template,
        hero_svg=hero_svg(),
        story_count=str(len(stories)),
        story_cards="\n".join(cards),
    )
    home = render(
        base,
        title="Dilan Stories | Little tales, big imagination",
        description="Playful, child-friendly stories written by Dilan.",
        root=".",
        main=home_main,
    )
    (output_dir / "index.html").write_text(home, encoding="utf-8")
    shutil.copy2(SRC_DIR / "styles.css", output_dir / "assets" / "styles.css")
    shutil.copy2(SRC_DIR / "app.js", output_dir / "assets" / "app.js")
    shutil.copy2(ROOT / "staticwebapp.config.json", output_dir / "staticwebapp.config.json")
    api_manifest = ROOT / "api" / "story-slugs.json"
    api_manifest.parent.mkdir(exist_ok=True)
    api_manifest.write_text(
        json.dumps([story.slug for story in stories], indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Built {len(stories)} stories in {output_dir}")
    return stories


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="output directory")
    args = parser.parse_args()
    build(args.output)


if __name__ == "__main__":
    main()

