# RSS citation migration: November 28, 2026

This is a deliberate change to the rendering of existing public entries, separate from ordinary daily publication. It does not add a sit or create new feed identities.

## What changes

The 13 entries dated **November 16 through November 28, 2026** previously displayed raw Markdown footnote markers. Their `content:encoded` bodies now contain readable numbered references, a Notes list and links back to repeated references. Bibliographic content and safe source links are retained. Definitions without a reference remain available; a missing definition is identified explicitly. Raw source HTML is escaped, and unsupported or unsafe link targets do not become active links.

All **81 GUIDs, permalinks, titles, descriptions and nominal publication dates** remain unchanged. The other **68 complete item blocks are byte-for-byte unchanged**, including October 16. Selecting its canonical repository filename does not introduce an unrelated update to its historical photograph-placeholder links. The two obsolete filenames remain accessible through [commit-pinned historical copies](../project/archive-filenames.md).

## Date convention

Every rebuild retains an existing publication date verbatim by GUID. New entries use noon in America/New_York on the recorded sit day, converted to UTC, so that an Eastern-Time reader sees the intended local date. The existing 81 midnight-UTC dates are preserved. Neither convention represents the exact hour of website publication. Keep the committed feed as the baseline when rebuilding.

## Validation

Regression tests cover reference order, definitions, repeated references, missing and unreferenced definitions, multiline notes, duplicate-definition rejection, safe links and escaped markup. Further tests preserve historical dates and October 16 content, reject duplicate sit dates and check the local-noon convention in winter and summer. The migration comparison checks every identity field and all unchanged item blocks. Ordinary rebuilds after the migration are idempotent.

[Subscription guide](./) · [Direct RSS XML feed](sits.xml) · [Publication workflow](../SETUP.md)
