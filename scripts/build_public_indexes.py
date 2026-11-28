#!/usr/bin/env python3
"""Generate navigation only from existing public repository Markdown."""
import argparse
from pathlib import Path
import re
from urllib.parse import quote


def label(text):
    return text.replace("[", r"\[").replace("]", r"\]").replace("|", r"\|")


def build_indexes(repo):
    notes = {}
    for p in sorted((repo / "field-notes").glob("20??-??-?? - *.md")):
        day, title = p.stem.split(" - ", 1)
        text = p.read_text(encoding="utf-8")
        fm = text.split("\n---", 1)[0] if text.startswith("---\n") else ""
        if not re.search(r"^date:\s*[\"']?" + re.escape(day) + r"[\"']?\s*$", fm, re.M):
            raise ValueError(f"Missing or mismatched public date: {p.name}")
        if day in notes:
            raise ValueError(f"Duplicate public sit date {day}; resolve the canonical filename first")
        notes[day] = (p.name, title)
    if not notes:
        raise ValueError("No public dated field notes; refusing an empty index")
    field = ["# Field Notes", "", "A sit is a recurring recorded field encounter. These curated public notes preserve what I observed, remembered, inferred and left open. [Concepts](../concepts/README.md) follow the vocabulary across encounters; [essays](../essays/README.md) develop sustained arguments; the [research roadmap](../RESEARCH-ROADMAP.md) connects questions with evidence and objections.", "", "[Read the illustrated website archive](https://ecologicalintentionality.org/field-notes) · [Subscription guide](https://samharrelson.github.io/ecological-intentionality-research/) · [Direct RSS XML](https://samharrelson.github.io/ecological-intentionality-research/sits.xml)", "", f"## {len(notes)} dated entries", "", "This index is generated from the public files in this directory. [Filename history](../project/archive-filenames.md) explains the canonical October 16 copy.", ""]
    for day, (name, title) in sorted(notes.items(), reverse=True):
        field.append(f"- [{day}: {label(title)}]({quote(name)})")
    concepts = ["# Concepts and Thinkers", "", "These pages gather the terms and interlocutors through which I develop and question the inquiry. Their formulations can change. [Field notes](../field-notes/README.md) supply dated encounters; [essays](../essays/README.md) connect them into arguments; the [research roadmap](../RESEARCH-ROADMAP.md) records open questions, bounded findings and objections.", "", "## Browse the public pages", "", "This alphabetical index is generated from the public Markdown in this directory.", ""]
    for p in sorted((repo / "concepts").glob("*.md"), key=lambda p: p.stem.casefold()):
        if p.name == "README.md":
            continue
        concepts.append(f"- [{label(p.stem)}]({quote(p.name)})")
    return {Path("field-notes/README.md"): "\n".join(field) + "\n", Path("concepts/README.md"): "\n".join(concepts) + "\n"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    repo = Path(args.repo).expanduser().resolve()
    stale = []
    for relative, content in build_indexes(repo).items():
        p = repo / relative
        if p.exists() and p.read_text(encoding="utf-8") == content:
            continue
        stale.append(str(relative))
        if args.apply:
            p.write_text(content, encoding="utf-8")
    print("Public indexes: " + (", ".join(stale) if stale else "current"))
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
