# Adventure Fixture Candidates

Status: planning notes, last checked 2026-05-05.

Purpose: identify real written adventures that can exercise LLM-6a adventure import better than synthetic-only fixtures. Do not import or commit adventure text until the license has been rechecked from the primary source and attribution requirements are recorded next to the fixture.

## Selection Rules

- Prefer CC BY, CC BY-SA, CC0/public-domain, or similarly permissive licenses.
- Treat NC licenses as link-only/reference-only for Myroll repo fixtures unless project policy explicitly changes.
- Treat "text only" licenses as text-only. Do not assume maps, art, layout, or bundled assets are covered unless the source says so.
- Purchased/published copyrighted PDFs may be used locally for private structure research, but do not commit renamed/paraphrased excerpts from them.
- Real fixtures are preferred for importer realism; synthetic fixtures remain useful for poisoned phrases, exact edge cases, and minimal contract tests.

## Recommended First Fixtures

### Gully of the Golden Gorgon

- Source: <https://robert-raulus.itch.io/gully-of-the-golden-gorgon>
- License note from source page: contents available under Creative Commons Attribution 4.0.
- Repo posture: good first verbatim fixture candidate with attribution after final license recheck.
- Why useful: compact Cairn 2e/OSR one-shot with town context, two factions, keyed ruin/dungeon content, curse/payoff structure, encounters, and items.
- Role in tests: first real committed import fixture; good for `6a-i` section identity/lifecycle and early `6a-ii` Spine shape.

### Knoll of Gnolls

- Source: <https://infinite-fractal.itch.io/knoll-of-gnolls>
- License note from source page: all game content licensed under CC BY-SA 4.0; art license is separately described.
- Repo posture: strong fixture candidate with attribution and share-alike handling; verify which assets are included before committing anything beyond text.
- Why useful: 40+ keyed locations, reference/player maps, stat blocks near rooms and on a dedicated stat-block page, treasure/room cross-references, spread-based reference maps.
- Role in tests: heavier dungeon-layout fixture after the importer handles a smaller real one-shot.

## Additional Strong Candidates

### Bloodhoney

- Source: <https://wuggy.itch.io/bloodhoney>
- License note from source page: text licensed under CC BY-SA 4.0.
- Repo posture: text candidate only unless maps/art are separately verified.
- Why useful: horror dungeon crawl, content warnings, separate PDF and GM/player maps, site history, monsters, and strong atmosphere/layout hazards.

### Praise Be, God of Filth

- Source: needs final primary-source URL recheck before use.
- License note from research: text reported as CC BY-SA 4.0.
- Repo posture: text candidate only after source/license verification.
- Why useful: compact pamphlet dungeon with 11 rooms, NPCs/monsters, spells, and magic item.

### VIPERBLOOD

- Source: <https://catshavenolord.itch.io/viperblood>
- License note from research: writing, map, and layout reported as CC BY-SA 4.0; some illustrations are only used with permission.
- Repo posture: writing/map/layout may be usable with attribution after verification; avoid restricted illustrations.
- Why useful: solo/choose-your-own dungeon shape, 15 rooms, traps, factions, quests, branching/cross-reference structure.

### One Page Dungeon Contest Compendiums

- Source: <https://www.dungeoncontest.com/>
- License note from submission rules: submissions must be CC BY-SA 4.0 and include the license URL.
- Repo posture: selected entries can be fixture candidates with attribution and share-alike handling after per-entry verification.
- Why useful: very high layout diversity, dense map/key pages, mixed orientation/typography, system-neutral shorthand, OCR/layout hazards.

### Basic Fantasy Adventure Line

- Candidate examples from research: `The Blackapple Brugh`, `The Chaotic Caves`, `Morgansfort`, `Fortress, Tomb, and Tower: The Glain Campaign`, `Adventure Anthology`.
- Source: final primary PDF/front-matter checks should use Basic Fantasy official downloads when possible.
- License posture: promising because recent Basic Fantasy materials are often CC BY-SA or OGL/open-content, but exact text/art/map status must be checked per PDF.
- Repo posture: do not commit until the specific PDF front matter is verified and attribution/license handling is clear.
- Why useful: D&D-adjacent multi-session structures, villages, wilderness, keyed dungeons, appendices, pregens/stat blocks, and old-school module assumptions.

### Cairn Official/Original Adventures

- Source: final candidate URLs need primary-page verification.
- License posture: Cairn ecosystem often uses CC BY-SA 4.0, but distinguish original first-party text from conversions of third-party adventures.
- Repo posture: original/first-party web text may become fixture material after license verification; conversions require extra care.
- Why useful: markdown-like web structure, compact stat blocks, OSR adventure lists, and source-format diversity.

## Reference-Only / Not First Repo Fixtures

### Tomb of the Serpent Kings v4

- Source: <https://coinsandscrolls.blogspot.com/2018/10/osr-tomb-of-serpent-kings-v4.html>
- License posture: CC BY-NC-SA reported in the PDF/post context.
- Repo posture: link-only/reference-only for now because NC is risky for product repo fixtures.
- Why useful anyway: excellent teaching dungeon with room dependencies, clues, traps, factions, maps, and explicit design notes.

## Current Recommendation

Start with `Gully of the Golden Gorgon` as the first real fixture candidate because the source page states CC BY 4.0 for the contents, the adventure is free and manageable, and the structure is real enough to test import without immediately starting with a 40+ room layout.

Use `Knoll of Gnolls` as the second fixture candidate once the importer can survive a smaller real module. It is better for stress-testing keyed-room density, stat-block placement, map/reference spread structure, and cross-references.
