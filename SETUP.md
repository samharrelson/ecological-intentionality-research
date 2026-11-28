# Publication workflow

The public website is [ecologicalintentionality.org](https://ecologicalintentionality.org). This repository stores a guarded, versioned export of notes **already deliberately published** through Obsidian.

## Source and privacy boundary

Only explicitly mapped public pages and the curated `Public/Tracking/Sits` and `Concepts` folders may enter the GitHub export. The `Public/Tracking/Essays` folder is **not** wholesale exported: its index and individually approved working essays are expressly allowlisted, so future unpublished drafts are excluded. See [PUBLIC-SOURCE-MAP.md](PUBLIC-SOURCE-MAP.md). Private working notes, audio attachments, and unresolved vault links are not mirrored. The privacy guard runs before every local push and again in GitHub Actions.

## Normal publication

1. Review and publish selected notes on the Obsidian website first.
2. Add any new sit to **All sits** in the public `Public/Tracking/Field Notes.md` archive and update Home's three-entry **Recent sits** section. Publish the archive before Home. The complete archive supplies RSS membership.
3. On the Mac, run this from the repository directory:

```bash
VAULT_PATH="$HOME/path/to/your/Obsidian-vault"
./scripts/publish.sh "$VAULT_PATH"
```

The script pulls remote changes with a fast-forward-only guard, exports the approved Markdown, generates the sits-only RSS file, runs the privacy guard, stages the public export and `docs` folder, commits, and pushes. If Terminal refuses the push with a 403 but GitHub Desktop is authenticated, push the one waiting commit from Desktop; do **not** repeat the export unnecessarily.

For a dry run from the repository root:

```bash
VAULT_PATH="$HOME/path/to/your/Obsidian-vault"
python3 scripts/sync_public_research.py --vault "$VAULT_PATH"
python3 scripts/build_public_indexes.py
python3 scripts/build_sits_feed.py --vault "$VAULT_PATH"
```

## RSS: Black Walnut Field Notes only

The generated `field-notes/README.md` and `concepts/README.md` provide repository navigation. The guarded publication script regenerates them from exported public files; CI checks that they are current. They contain no private source inventory. Resolve duplicate sit dates before generation; see [the October 16 filename history](project/archive-filenames.md).

The feed is generated at `docs/sits.xml`. It contains the dated sit links intentionally listed under **All sits** in the public `Public/Tracking/Field Notes.md` archive, cross-checked against exported public `field-notes/` metadata. Month subheadings can organize that complete archive. Home's **Recent sits** section is a fallback only when the archive file is absent. An existing empty or invalid archive fails without falling back to Home, and the builder refuses to remove an existing feed item. Creating a file in the Sits folder alone doesn't add it to RSS; editing Sources, thinker pages, site layout or other research notes does not create a feed item.

Every entry has a permanent `https://ecologicalintentionality.org/sits/YYYY-MM-DD` GUID and link, the public sit title and short description, and a stable timestamp corresponding to the *sit date*. That timestamp is **not** claimed to be the exact website publishing hour. Revisions of an older sit can update its description, but not its identity or feed date. Duplicate exported dates now fail rather than choosing a stale filename; the canonical October 16 copy is documented in [the filename history](project/archive-filenames.md). The feed includes the full **already-public, guarded Markdown sit body** in `content:encoded`, rendered as safe HTML with numbered footnotes and retained bibliography. The short `description` remains as the preview. It never reads the private field journal or copies photographs, recordings, or private vault paths into XML. Links to public concept notes can point to their public GitHub copies.

### Stable dates and the November 28 citation migration

The builder reads the existing `docs/sits.xml` before rebuilding and preserves each existing `pubDate` verbatim by GUID. Keep that file as the baseline; deleting it would discard the retained date history. For a future entry, the nominal time is **12:00 noon in America/New_York on the recorded sit day**, converted to UTC for RSS. This avoids presenting a new Eastern-Time sit as the preceding day and accounts for daylight saving time. The nominal time is a convention, not a claim about the actual publishing hour. The 81 existing midnight-UTC timestamps remain unchanged.

The [November 28 renderer migration](docs/rss-migration-2026-11-28.md) deliberately updates only the 13 footnote-bearing historical bodies. It retains the other 68 complete item blocks. The canonical October 16 file is now selected unambiguously; its legacy feed photograph-placeholder links are retained when that is the only rendering difference, avoiding an unrelated historical edit. References and definitions become numbered citations, repeated references have distinct return links, missing definitions are disclosed, and raw HTML and unsafe links remain excluded.

### Enable RSS hosting once

This is a small independent GitHub Pages site, not a replacement for Obsidian Publish.

1. Run the normal publication script once and push the commit, creating `docs/sits.xml`.
2. In this GitHub repository, open **Settings → Pages**.
3. Under **Build and deployment**, choose **Deploy from a branch**, then **main** and **/docs**, and save.
4. After the Pages deployment succeeds, subscribe in Inoreader or NetNewsWire to:

   **https://samharrelson.github.io/ecological-intentionality-research/sits.xml**

5. The RSS link in the Obsidian public Home page can now be published. The RSS hosting does not affect Obsidian Publish's separate built-in all-site `/rss.xml` feed.

Future public-sit publication requires no new RSS-specific command: the existing guarded publication workflow updates the XML automatically. Because its contents are deterministic, routine site edits alone leave the XML unchanged. Editing an older sit may update its HTML content, but the stable GUID and sit-day publication date will not turn that revision into a new feed item. Feed readers may cache previously imported summaries until they refresh.

To change the public RSS URL in the future, update the `FEED` constant in `scripts/build_sits_feed.py` only after a stable destination has been configured and tested.
