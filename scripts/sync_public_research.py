#!/usr/bin/env python3
"""
Conservative one-way exporter from an Obsidian public layer to this repository.

Default behavior is DRY RUN. Pass --apply to write files.

Privacy rule:
- The script only reads an explicit allowlist under Public/Tracking.
- Wikilinks become clickable only when the target is also in that allowlist.
- Unresolved or non-public wikilinks degrade to plain text, so private vault
  structure is not exposed through generated GitHub links.
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from urllib.parse import quote

ALLOWED_ROOT = Path("Public/Tracking")

BLOCKED_PATH_MARKERS = (
    "Daily Notes",
    "Field Journal",
    "CIIS",
    "Zotero",
    "People",
    "Media",
    "Private",
    ".obsidian",
)

EXACT_FILES = {
    Path("Public/Tracking/Where the Inquiry Stands.md"): Path("project/where-the-inquiry-stands.md"),
    Path("Public/Tracking/How the Inquiry Developed.md"): Path("project/how-the-inquiry-developed.md"),
    Path("Public/Tracking/Sources & Reading.md"): Path("project/sources-and-reading.md"),
    Path("Public/Tracking/About the Practice.md"): Path("method/about-the-practice.md"),
    # Current Essays locations and former root locations are alternatives.
    # The duplicate-destination guard rejects both copies existing together.
    Path("Public/Tracking/Essays/Argumentative Genealogy in Practice.md"): Path("method/argumentative-genealogy-in-practice.md"),
    Path("Public/Tracking/Argumentative Genealogy in Practice.md"): Path("method/argumentative-genealogy-in-practice.md"),
    Path("Public/Tracking/Essays/Argument Revision Template.md"): Path("method/argument-revision-template.md"),
    Path("Public/Tracking/Argument Revision Template.md"): Path("method/argument-revision-template.md"),
    Path("Public/Tracking/Sit Template.md"): Path("method/sit-template.md"),
    # Only individually approved public essay sources are eligible for export.
    # Verify each new essay on the public website before running the exporter.
    # Current and legacy names are alternatives, not separate publications.
    # A collision guard below refuses two sources for the same destination.
    Path("Public/Tracking/Essays/Overview.md"): Path("essays/README.md"),
    Path("Public/Tracking/Essays/Essays.md"): Path("essays/README.md"),
    Path("Public/Tracking/Essays/Consciousness in a World We Cannot Possess.md"): Path("essays/consciousness-in-a-world-we-cannot-possess.md"),
    Path("Public/Tracking/Essays/Whose Good - Ecological Intentionality and the Formation of Practical Purpose.md"): Path("essays/whose-good.md"),
    Path("Public/Tracking/Essays/Whose Good.md"): Path("essays/whose-good.md"),
    Path("Public/Tracking/Essays/Whose Good?.md"): Path("essays/whose-good.md"),
    Path("Public/Tracking/Essays/What Flesh Explains.md"): Path("essays/what-flesh-explains.md"),
    Path("Public/Tracking/Essays/How a Purpose Takes Shape.md"): Path("essays/how-a-purpose-takes-shape.md"),
    Path("Public/Tracking/Essays/A Life of Its Own.md"): Path("essays/a-life-of-its-own.md"),
    Path("Public/Tracking/Essays/Seeing a Life Develop.md"): Path("essays/seeing-a-life-develop.md"),
    Path("Public/Tracking/Essays/Learning, Flesh, and Continuing Lives.md"): Path("essays/learning-flesh-and-continuing-lives.md"),
    Path("Public/Tracking/Essays/What Fuller Understanding Requires.md"): Path("essays/what-fuller-understanding-requires.md"),
    Path("Public/Tracking/Essays/A Commitment with a Future.md"): Path("essays/a-commitment-with-a-future.md"),
    Path("Public/Tracking/Essays/Who Has a Say in the Record.md"): Path("essays/who-has-a-say-in-the-record.md"),
    Path("Public/Tracking/Essays/November 30 Research Statement.md"): Path("essays/november-30-research-statement.md"),
}

FOLDER_MAP = {
    Path("Public/Tracking/Sits"): Path("field-notes"),
    Path("Public/Tracking/Concepts"): Path("concepts"),
}


def assert_safe_source(rel: Path) -> None:
    rel_s = rel.as_posix()
    if not rel_s.startswith(ALLOWED_ROOT.as_posix() + "/"):
        raise RuntimeError(f"Refusing non-public source path: {rel}")
    for marker in BLOCKED_PATH_MARKERS:
        if marker.lower() in rel_s.lower():
            raise RuntimeError(f"Blocked source marker {marker!r} in {rel}")


def strip_publish_frontmatter(text: str) -> str:
    """Keep descriptive YAML while dropping website-routing/publish-only keys."""
    if not text.startswith("---\n"):
        return text

    end = text.find("\n---\n", 4)
    if end == -1:
        return text

    body = text[end + 5:]
    fm = text[4:end].splitlines()
    kept = []

    for line in fm:
        key = line.split(":", 1)[0].strip().lower() if ":" in line else ""
        if key in {"permalink", "publish", "published", "share", "cssclasses", "status", "cover", "image"}:
            continue
        kept.append(line)

    if not kept:
        return body.lstrip()

    return "---\n" + "\n".join(kept) + "\n---\n" + body.lstrip()


def iter_source_pairs(vault: Path):
    """Yield (source_path, source_relative_path, repo_destination_relative_path)."""
    emitted_destinations = set()
    for rel, dest in EXACT_FILES.items():
        src = vault / rel
        if src.exists():
            assert_safe_source(rel)
            if dest in emitted_destinations:
                raise RuntimeError(f"Multiple approved sources map to {dest}; resolve the renamed essay duplicate")
            emitted_destinations.add(dest)
            yield src, rel, dest

    for source_rel, dest_dir in FOLDER_MAP.items():
        src_dir = vault / source_rel
        if not src_dir.exists():
            continue
        for src in sorted(src_dir.glob("*.md")):
            rel = src.relative_to(vault)
            assert_safe_source(rel)
            dest = dest_dir / src.name
            if dest in emitted_destinations:
                raise RuntimeError(f"Multiple public sources map to {dest}")
            emitted_destinations.add(dest)
            yield src, rel, dest


def normalize_wiki_target(target: str) -> tuple[str, str | None]:
    """
    Return (note_target, heading).
    Block references are intentionally not reproduced on GitHub.
    """
    target = target.strip()
    heading = None

    if "#" in target:
        target, heading = target.split("#", 1)

    if "^" in target:
        target = target.split("^", 1)[0]

    target = target.strip()
    if target.lower().endswith(".md"):
        target = target[:-3]

    return target, heading.strip() if heading else None


def github_anchor(heading: str) -> str:
    """
    Approximate GitHub's heading slug for ordinary Markdown headings.
    Good for normal prose headings; unusual punctuation may still fall back
    to linking the note rather than relying on the fragment.
    """
    s = heading.strip().lower()
    s = re.sub(r"[^\w\- ]", "", s, flags=re.UNICODE)
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-{2,}", "-", s)
    return s.strip("-")


def build_public_index(pairs):
    """
    Build only from exportable public sources.

    Returns:
      by_full_target: normalized vault-relative target -> repo destination
      by_title: unique lowercase filename stem -> repo destination
    """
    by_full_target = {}
    title_candidates = {}

    for _src, source_rel, dest_rel in pairs:
        source_no_ext = source_rel.with_suffix("").as_posix()
        by_full_target[source_no_ext.lower()] = dest_rel

        title = source_rel.stem.strip().lower()
        title_candidates.setdefault(title, []).append(dest_rel)

    by_title = {
        title: dests[0]
        for title, dests in title_candidates.items()
        if len(dests) == 1
    }
    return by_full_target, by_title


def resolve_public_target(target: str, by_full_target, by_title):
    note_target, heading = normalize_wiki_target(target)

    # Explicit vault path.
    explicit = note_target.replace("\\", "/").strip("/")
    if explicit.lower() in by_full_target:
        return by_full_target[explicit.lower()], heading

    # Some public notes use Public/Tracking/... paths without extension.
    prefixed = f"Public/Tracking/{explicit}".lower()
    if prefixed in by_full_target:
        return by_full_target[prefixed], heading

    # Short Obsidian link by note title.
    title = Path(note_target).name.strip().lower()
    if title in by_title:
        return by_title[title], heading

    return None, heading


def relative_markdown_link(current_dest: Path, target_dest: Path, heading: str | None) -> str:
    rel = os.path.relpath(target_dest, start=current_dest.parent).replace(os.sep, "/")
    href = quote(rel, safe="/._-()")
    if heading:
        anchor = github_anchor(heading)
        if anchor:
            href += "#" + quote(anchor, safe="-_")
    return href


def convert_wikilinks(text: str, current_dest: Path, by_full_target, by_title):
    """
    Convert only known public wikilinks to GitHub-relative Markdown links.
    Anything else becomes readable plain text, not a link to private structure.
    """
    converted = 0
    flattened = 0

    # Do not export media bytes or reveal local attachment filenames.
    # The audio introduction remains hosted on the already-public website.
    def embed_repl(match):
        nonlocal flattened
        target = match.group(1).strip()
        alias = (match.group(2) or "").strip()
        flattened += 1
        if target.lower().startswith("walnut-audio-") or target.lower().endswith((".mp3", ".m4a", ".wav", ".ogg")):
            return "[Listen to the field recording on the website](https://ecologicalintentionality.org/inquiry#hear-the-practice)"
        # Date-specific illustrated URL, without exporting attachment paths.
        dated = re.fullmatch(r"field-notes/(20\d{2}-\d{2}-\d{2}) - [^/]+\.md", current_dest.as_posix())
        image_page = (
            f"https://ecologicalintentionality.org/sits/{dated.group(1)}"
            if dated else "https://ecologicalintentionality.org/"
        )
        # A numeric embed alias is an Obsidian display width, not alt text.
        if not alias or alias.isdigit() or re.fullmatch(r"\d+x\d+", alias):
            return f"*Photograph available on the [illustrated field-notes site]({image_page}).*"
        return f"*{alias}*"

    text = re.sub(r'!\[\[([^\]|]+)(?:\|([^\]]+))?\]\]', embed_repl, text)

    def link_repl(match):
        nonlocal converted, flattened
        raw_target = match.group(1).strip()
        alias = match.group(2)

        # A heading-only Obsidian link is a same-page link, not a note title.
        if raw_target.startswith("#"):
            heading = raw_target[1:].split("^", 1)[0].strip()
            label = (alias or heading).strip()
            anchor = github_anchor(heading)
            if anchor:
                converted += 1
                return f"[{label}](#{quote(anchor, safe='-_')})"
            flattened += 1
            return label

        note_target, _heading = normalize_wiki_target(raw_target)
        label = (alias or Path(note_target).name).strip()

        resolved, heading = resolve_public_target(raw_target, by_full_target, by_title)
        if resolved is None:
            flattened += 1
            return label

        converted += 1
        href = relative_markdown_link(current_dest, resolved, heading)
        return f"[{label}]({href})"

    text = re.sub(r'\[\[([^\]|]+)(?:\|([^\]]+))?\]\]', link_repl, text)
    return text, converted, flattened


def convert_public_transcript_callout(text: str) -> str:
    """Keep the public transcript accessible and collapsible on GitHub."""
    pattern = re.compile(
        r"(?m)^> \[!note\]- (Read the transcript \(lightly edited\))\n((?:>.*\n)*)"
    )

    def replace(match):
        lines = match.group(2).splitlines()
        transcript = "\n".join(line[2:] if line.startswith("> ") else "" for line in lines).strip()
        return f"<details>\n<summary>{match.group(1)}</summary>\n\n{transcript}\n\n</details>\n"

    return pattern.sub(replace, text)


def normalize(text: str, current_dest: Path, by_full_target, by_title):
    text = strip_publish_frontmatter(text)
    text, converted, flattened = convert_wikilinks(
        text, current_dest, by_full_target, by_title
    )
    text = convert_public_transcript_callout(text)
    return text.rstrip() + "\n", converted, flattened


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--vault", required=True, help="Path to the Obsidian vault root")
    p.add_argument("--repo", default=".", help="Path to repository root")
    p.add_argument("--apply", action="store_true", help="Actually write changes")
    args = p.parse_args()

    vault = Path(args.vault).expanduser().resolve()
    repo = Path(args.repo).expanduser().resolve()

    if not (vault / "Public" / "Tracking").exists():
        raise SystemExit(f"Public/Tracking not found under vault: {vault}")

    pairs = list(iter_source_pairs(vault))
    by_full_target, by_title = build_public_index(pairs)

    changed = 0
    total_converted = 0
    total_flattened = 0

    for src, _source_rel, dest_rel in pairs:
        dest = repo / dest_rel
        new_text, converted, flattened = normalize(
            src.read_text(encoding="utf-8"),
            dest_rel,
            by_full_target,
            by_title,
        )
        old_text = dest.read_text(encoding="utf-8") if dest.exists() else None

        total_converted += converted
        total_flattened += flattened

        if old_text == new_text:
            continue

        action = "UPDATE" if dest.exists() else "ADD"
        print(f"{action:6} {dest}")

        if args.apply:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(new_text, encoding="utf-8")

        changed += 1

    print()
    if args.apply:
        print(f"Applied {changed} changed file(s).")
    else:
        print(f"Dry run: {changed} file(s) would change. Re-run with --apply to write.")

    print(f"Converted {total_converted} known public wikilink(s) to GitHub links.")
    print(f"Flattened {total_flattened} embedded/unresolved/non-public wikilink(s) to plain text.")
    print("No files were deleted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
