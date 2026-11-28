#!/usr/bin/env python3
"""Build a *sits-only* RSS feed from the curated public Obsidian index.

The Obsidian Field Notes.md "All sits" links are the feed allowlist.
Home.md "Recent sits" remains a fallback for vaults without the archive index.
Descriptions and full-text HTML come only from already-exported public field notes.
No private vault paths, unindexed notes, or page-edit timestamps are syndicated.
"""
from __future__ import annotations

import argparse
from html import escape
import posixpath
from urllib.parse import quote, unquote, urlsplit
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo
from email.utils import format_datetime
from pathlib import Path
import re
import xml.etree.ElementTree as ET

SITE = "https://ecologicalintentionality.org"
FEED = "https://samharrelson.github.io/ecological-intentionality-research/sits.xml"
ATOM = "http://www.w3.org/2005/Atom"
CONTENT = "http://purl.org/rss/1.0/modules/content/"
ET.register_namespace("atom", ATOM)
ET.register_namespace("content", CONTENT)
DATE_PATTERN = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")


def frontmatter(text: str) -> dict[str, str]:
    """Read only simple one-line public metadata; never the note body."""
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end < 0:
        return {}
    result = {}
    for line in text[4:end].splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip().lower() in {"date", "description"}:
            result[key.strip().lower()] = value.strip().strip('"').strip("'")
    return result


def body_without_frontmatter(text: str) -> str:
    """Use the public note body, never its publication-routing YAML metadata."""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end >= 0:
            return text[end + 5:].strip()
    return text.strip()


def public_link(url: str) -> str | None:
    """Keep external links and allowlisted public GitHub Markdown references."""
    parsed = urlsplit(url)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return url
    if parsed.scheme or parsed.netloc or url.startswith("/"):
        return None
    decoded = unquote(parsed.path)
    path = posixpath.normpath(posixpath.join("field-notes", decoded))
    if (
        path.startswith(("concepts/", "field-notes/", "project/", "method/"))
        and path.endswith(".md")
        and ".." not in path.split("/")
    ):
        return (
            "https://github.com/samharrelson/ecological-intentionality-research/blob/main/"
            + quote(path, safe="/._-")
            + (("#" + quote(parsed.fragment, safe="-_")) if parsed.fragment else "")
        )
    return None


def inline_html(text: str, footnote_ref=None) -> str:
    """Render basic Markdown without trusting raw HTML or local links."""
    links = []

    def render_link(match):
        label, url = match.group(1), match.group(2)
        if match.group(0).startswith("!"):
            # No remote images or private media in RSS.
            return label
        href = public_link(url)
        if not href:
            return label
        links.append(f'<a href="{escape(href, quote=True)}">{escape(label)}</a>')
        return f"FEEDLINKPLACEHOLDER{len(links) - 1}END"

    text = re.sub(r"!?\[([^\]]+)\]\(([^)\s]+)\)", render_link, text)
    notes = []
    note_marker = "FEEDNOTEPLACEHOLDER"
    while note_marker in text or any(note_marker in value for value in links):
        note_marker += "X"
    if footnote_ref is not None:
        def render_note(match):
            notes.append(footnote_ref(match.group(1)))
            return f"{note_marker}{len(notes) - 1}END"
        # Links have already been escaped and protected: never insert generated
        # citation markup inside a source-supplied URL or HTML attribute.
        text = re.sub(r"\[\^([^\]\n]+)\]", render_note, text)
    escaped = escape(text)
    escaped = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)
    for i, value in enumerate(notes):
        escaped = escaped.replace(f"{note_marker}{i}END", value)
    for i, value in enumerate(links):
        escaped = escaped.replace(f"FEEDLINKPLACEHOLDER{i}END", value)
    return escaped


def markdown_to_html(text: str, note_prefix: str = "note") -> str:
    """Render already-public Markdown as reader-friendly, sanitized HTML."""
    source_lines = body_without_frontmatter(text).splitlines()
    lines = []
    definitions = {}
    i = 0
    while i < len(source_lines):
        found = re.match(r"^\[\^([^\]\n]+)\]:[ \t]*(.*)$", source_lines[i])
        if not found:
            lines.append(source_lines[i]); i += 1
            continue
        key, first = found.groups()
        if key in definitions:
            raise ValueError(f"Duplicate footnote definition: {key}")
        parts = [first]
        i += 1
        while i < len(source_lines):
            line = source_lines[i]
            if line.startswith(("    ", "\t")):
                parts.append(line.strip()); i += 1
            elif not line.strip() and i + 1 < len(source_lines) and source_lines[i + 1].startswith(("    ", "\t")):
                parts.append(""); i += 1
            else:
                break
        definitions[key] = "\n".join(parts)
        lines.append("")
    numbers = {}
    occurrences = {}
    # Only generated numeric IDs and a restricted prefix enter attributes.
    prefix = re.sub(r"[^a-zA-Z0-9_-]", "-", note_prefix)

    def reference(key):
        number = numbers.setdefault(key, len(numbers) + 1)
        count = occurrences.get(key, 0) + 1
        occurrences[key] = count
        return (f'<sup id="{prefix}-ref-{number}-{count}"><a href="#{prefix}-{number}" '
                f'aria-label="Note {number}">{number}</a></sup>')

    def render_inline(value):
        return inline_html(value, reference)
    fragments = []
    paragraph = []
    bullets = []
    quoted = []

    def flush_para():
        if paragraph:
            fragments.append("<p>" + render_inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    def flush_bullets():
        if bullets:
            fragments.append("<ul>" + "".join("<li>" + render_inline(x) + "</li>" for x in bullets) + "</ul>")
            bullets.clear()

    def flush_quote():
        if quoted:
            fragments.append("<blockquote><p>" + render_inline(" ".join(quoted)) + "</p></blockquote>")
            quoted.clear()

    for raw in lines:
        line = raw.strip()
        if not line:
            flush_para()
            flush_bullets()
            flush_quote()
            continue
        heading = re.match(r"^(#{1,5})\s+(.+)$", line)
        bullet = re.match(r"^[-*]\s+(.+)$", line)
        quote_line = re.match(r"^>\s?(.*)$", line)
        if heading:
            flush_para(); flush_bullets(); flush_quote()
            level = min(len(heading.group(1)) + 1, 6)
            fragments.append(f"<h{level}>" + render_inline(heading.group(2)) + f"</h{level}>")
        elif quote_line:
            flush_para(); flush_bullets()
            quoted.append(quote_line.group(1))
        elif bullet:
            flush_para(); flush_quote()
            bullets.append(bullet.group(1))
        else:
            flush_bullets(); flush_quote()
            paragraph.append(line)

    flush_para(); flush_bullets(); flush_quote()
    # Retain unreferenced bibliography rather than silently discarding it.
    for key in definitions:
        numbers.setdefault(key, len(numbers) + 1)
    if numbers:
        items = []
        for key, number in numbers.items():
            definition = definitions.get(key, f"Missing footnote definition: {key}.")
            paragraphs = ["<p>" + inline_html(" ".join(part.splitlines())) + "</p>"
                          for part in definition.split("\n\n")]
            backlinks = " ".join(
                f'<a href="#{prefix}-ref-{number}-{n}" aria-label="Back to reference {number}.{n}">↩{n}</a>'
                for n in range(1, occurrences.get(key, 0) + 1)
            )
            items.append(f'<li id="{prefix}-{number}">' + "".join(paragraphs) + backlinks + "</li>")
        fragments.append('<section class="footnotes" aria-label="Notes"><h3>Notes</h3><ol>' + "".join(items) + '</ol></section>')
    return "\n".join(fragments)


def read_public_index(vault: Path) -> str:
    """Prefer the complete archive; an existing invalid index must fail closed."""
    index = vault / "Public/Tracking/Field Notes.md"
    if not index.exists():
        index = vault / "Public/Tracking/Home.md"
    if not index.is_file():
        raise ValueError("Cannot locate the public sit index, refusing to build feed.")
    return index.read_text(encoding="utf-8")


def curated_sits(index_text: str) -> list[tuple[str, str]]:
    """Read dated links from the archive or the legacy Home index."""
    section = re.search(r"(?ms)^## (?:All sits|Recent sits)\s*\n(.*?)(?=^## |\Z)", index_text)
    if not section:
        raise ValueError("No 'All sits' or 'Recent sits' section in the public sit index.")
    results = []
    seen = set()
    for line in section.group(1).splitlines():
        if not line.lstrip().startswith("- "):
            continue
        wiki = re.search(r"\[\[([^\]|]+)\|([^\]]+)\]\]", line)
        web = re.search(r"\[([^\]]+)\]\((https://ecologicalintentionality\.org/sits/20\d{2}-\d{2}-\d{2})\)", line)
        if wiki:
            target, label = wiki.groups()
            if not (target.startswith("Public/Tracking/Sits/") or re.match(r"20\d{2}-\d{2}-\d{2} - ", target)):
                continue
            match = DATE_PATTERN.search(target)
        elif web:
            label, target = web.groups()
            match = DATE_PATTERN.search(target)
        else:
            continue
        if not match:
            continue
        day = match.group(1)
        date.fromisoformat(day)
        if day in seen:
            continue
        seen.add(day)
        title = label.split(": ", 1)[1] if ": " in label else label
        results.append((day, title.strip()))
    if not results:
        raise ValueError("No dated public sit links were found in the public sit index.")
    return results


def public_metadata(notes_dir: Path) -> dict[str, dict[str, str]]:
    """Use only exported public notes, never arbitrary vault or note body text."""
    result = {}
    for path in sorted(notes_dir.glob("20??-??-?? - *.md")):
        day_match = DATE_PATTERN.match(path.name)
        if not day_match:
            continue
        day = day_match.group(1)
        metadata = frontmatter(path.read_text(encoding="utf-8"))
        if metadata.get("date") != day or not metadata.get("description"):
            continue
        if day in result:
            raise ValueError(f"Duplicate exported sit date: {day}; choose the canonical filename")
        result[day] = {"date": day, "description": metadata["description"], "body": path.read_text(encoding="utf-8")}
    return result


def build_xml(index_text: str, notes_dir: Path, existing_xml: bytes | None = None) -> bytes:
    curated = curated_sits(index_text)
    metadata = public_metadata(notes_dir)
    existing = {}
    if existing_xml is not None:
        for old in ET.fromstring(existing_xml).findall("./channel/item"):
            guid = old.findtext("guid")
            if not guid or guid in existing or not old.findtext("pubDate"):
                raise ValueError("Existing feed has a missing/duplicate GUID or missing publication date")
            existing[guid] = old
    missing = sorted(day for day, _ in curated if day not in metadata)
    if missing:
        raise ValueError("Public index lists dates without matching exported sit metadata: " + ", ".join(missing))
    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    ET.SubElement(channel, "title").text = "Black Walnut Field Notes | Ecological Intentionality"
    ET.SubElement(channel, "link").text = SITE
    ET.SubElement(channel, "description").text = (
        "Newly curated field sits with a black walnut and related places. "
        "Excludes research-page edits, thinker pages, and private notes."
    )
    ET.SubElement(channel, "language").text = "en-us"
    ET.SubElement(channel, f"{{{ATOM}}}link", href=FEED, rel="self", type="application/rss+xml")
    for day, title in sorted(curated, reverse=True):
        permalink = f"{SITE}/sits/{day}"
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = title
        ET.SubElement(item, "link").text = permalink
        ET.SubElement(item, "guid", isPermaLink="true").text = permalink
        ET.SubElement(item, "description").text = metadata[day]["description"]
        rendered = markdown_to_html(metadata[day]["body"], note_prefix="note-" + day)
        old = existing.get(permalink)
        if old is not None:
            old_html = old.findtext(f"{{{CONTENT}}}encoded") or ""
            # October 16's old feed used a stale filename's homepage photo
            # placeholders. Selecting the canonical file must not cause an
            # unrelated historical content edit during citation migration.
            upgraded_photo_links = old_html.replace(
                f'<a href="{SITE}/">illustrated field-notes site</a>',
                f'<a href="{permalink}">illustrated field-notes site</a>',
            )
            if rendered == upgraded_photo_links:
                rendered = old_html
        ET.SubElement(item, f"{{{CONTENT}}}encoded").text = rendered
        # Preserve every existing date verbatim. Future entries use noon in
        # America/New_York, a nominal local sit day, not a claimed posting hour.
        stamp = datetime.combine(date.fromisoformat(day), time(12), tzinfo=ZoneInfo("America/New_York"))
        ET.SubElement(item, "pubDate").text = (
            old.findtext("pubDate") if old is not None
            else format_datetime(stamp.astimezone(timezone.utc), usegmt=True)
        )
    ET.indent(root, space="  ")
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8") + b"\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--vault", required=True, help="Obsidian vault root")
    parser.add_argument("--repo", default=".", help="Public research repo root")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    vault = Path(args.vault).expanduser().resolve()
    repo = Path(args.repo).expanduser().resolve()
    dest = repo / "docs/sits.xml"
    old = dest.read_bytes() if dest.is_file() else None
    xml = build_xml(read_public_index(vault), repo / "field-notes", existing_xml=old)
    if old is not None:
        # Navigation edits must not silently discard the published feed history.
        # Any deliberate removal needs a separate review.
        old_guids = {item.findtext("guid") for item in ET.fromstring(old).findall("./channel/item")}
        new_guids = {item.findtext("guid") for item in ET.fromstring(xml).findall("./channel/item")}
        if None in old_guids or "" in old_guids:
            raise ValueError("Existing feed has an item without a GUID, refusing to write.")
        removed = old_guids - new_guids
        if removed:
            raise ValueError("Feed would remove existing sits, refusing to write: " + ", ".join(sorted(removed)))
    if old == xml:
        print("Sit-only RSS unchanged (no new sit or metadata change).")
        return 0
    if args.apply:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(xml)
    print(f"{'Wrote' if args.apply else 'Would write'} {dest} ({len(xml)} bytes, {xml.count(b'<item>')} sits).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
