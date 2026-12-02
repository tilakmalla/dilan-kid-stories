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
REQUIRED_METADATA = {"title", "author", "illustration"}
SUMMARY_LENGTH = 140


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


def summarize(paragraphs: tuple[str, ...], limit: int = SUMMARY_LENGTH) -> str:
    text = " ".join(" ".join(paragraphs).split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" .,!") + "…"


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
        summary=metadata.get("summary") or summarize(paragraphs),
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
        "beach": """
          <circle cx=\"100\" cy=\"28\" r=\"14\" fill=\"#ffd66b\"/>
          <path d=\"M0 70q16-8 32 0t32 0 32 0 32 0v58H0Z\" fill=\"#5ea4cf\"/>
          <path d=\"M0 92q32-14 64-4t64-6v46H0Z\" fill=\"#f3d38b\"/>
          <path d=\"M38 98V78h6v6h6v-6h6v6h6v-6h6v20Z\" fill=\"#e8ad39\" stroke=\"#26334a\" stroke-width=\"3\" stroke-linejoin=\"round\"/>
          <path d=\"M53 78V64l10 4-10 4\" fill=\"#ff8178\" stroke=\"#26334a\" stroke-width=\"2\" stroke-linejoin=\"round\"/>
          <g fill=\"#fff\" stroke=\"#26334a\" stroke-width=\"2.5\">
            <ellipse cx=\"93\" cy=\"77\" rx=\"2.5\" ry=\"7\"/><ellipse cx=\"100\" cy=\"77\" rx=\"2.5\" ry=\"7\"/>
            <ellipse cx=\"96\" cy=\"102\" rx=\"10\" ry=\"8\"/><circle cx=\"96\" cy=\"89\" r=\"7\"/>
          </g>
        """,
        "mushroom": """
          <path d=\"M10 112h108\" stroke=\"#77c68f\" stroke-width=\"10\" stroke-linecap=\"round\"/>
          <path d=\"M54 72h20l4 36H50Z\" fill=\"#fff6e8\" stroke=\"#26334a\" stroke-width=\"3\" stroke-linejoin=\"round\"/>
          <path d=\"M60 108V95q4-7 8 0v13\" fill=\"#694b78\"/>
          <path d=\"M24 74q2-42 40-42t40 42Z\" fill=\"#ff8178\" stroke=\"#26334a\" stroke-width=\"3\" stroke-linejoin=\"round\"/>
          <g fill=\"#fff\"><circle cx=\"46\" cy=\"56\" r=\"6\"/><circle cx=\"68\" cy=\"44\" r=\"5\"/><circle cx=\"84\" cy=\"62\" r=\"5\"/></g>
          <path d=\"M52 16l6 6 6-10 6 10 6-6-2 12H54Z\" fill=\"#ffd66b\" stroke=\"#26334a\" stroke-width=\"2.5\" stroke-linejoin=\"round\"/>
          <path d=\"M96 96h8v12h-8Z\" fill=\"#fff6e8\" stroke=\"#26334a\" stroke-width=\"2.5\"/>
          <path d=\"M88 97q12-16 24 0Z\" fill=\"#7ed5a3\" stroke=\"#26334a\" stroke-width=\"2.5\" stroke-linejoin=\"round\"/>
        """,
        "waterfall": """
          <path d=\"M8 20h44v64H8ZM76 20h44v64H76Z\" fill=\"#a98d7a\"/>
          <path d=\"M8 20h44M76 20h44\" stroke=\"#77c68f\" stroke-width=\"8\" stroke-linecap=\"round\"/>
          <path d=\"M44 18h40v72H44Z\" fill=\"#7fc3e8\"/>
          <path d=\"M54 26v56M64 24v60M74 26v56\" stroke=\"#fff\" stroke-width=\"3\" stroke-linecap=\"round\" opacity=\".8\"/>
          <path d=\"M0 88q32-8 64 0t64 0v40H0Z\" fill=\"#5ea4cf\"/>
          <g fill=\"#78849a\"><ellipse cx=\"28\" cy=\"98\" rx=\"12\" ry=\"6\"/><ellipse cx=\"100\" cy=\"102\" rx=\"10\" ry=\"5\"/></g>
          <g fill=\"#fff\"><circle cx=\"46\" cy=\"92\" r=\"3\"/><circle cx=\"84\" cy=\"91\" r=\"3\"/><circle cx=\"64\" cy=\"99\" r=\"2.5\"/></g>
          <path d=\"m106 6 3 6 6 3-6 3-3 6-3-6-6-3 6-3Z\" fill=\"#ffd66b\"/>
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
        body = "\n".join(
            f"<p>{html.escape(paragraph).replace(chr(10), '<br>' + chr(10))}</p>"
            for paragraph in story.paragraphs
        )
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
        title="Dilan's Story Notebook",
        description="Stories written by Dilan, typed up together and published so he stays excited to write more.",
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

