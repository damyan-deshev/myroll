# Myroll Decision Register

Date: 2026-05-02

## DR-001: Use A Local Backend For MVP Persistence

Decision: use FastAPI as a local control plane and SQLite as durable source of truth.

Rationale:
- Browser IndexedDB persistence is not a good primary durability story for this use case.
- A local backend gives migrations, backups, stable data paths, seeded demos, and a path toward richer local runtime services.

Consequences:
- Browser storage is downgraded to UI runtime/cache.
- Backend startup and database hygiene become product-critical.

## DR-002: SQLite With Defensive Defaults

Decision: every SQLite connection must enable:

```text
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 5000;
```

Rationale:
- Foreign keys must be enforced, not decorative.
- WAL and busy timeout make local development/runtime behavior more robust.

Consequences:
- PRAGMAs must be installed through the SQLAlchemy connection event hook.
- Tests must verify runtime connections, not only migration/init connections.

## DR-003: Alembic From Day One

Decision: use Alembic immediately.

Rationale:
- Local-first data lives long enough to need migrations.
- A homegrown schema bootstrap would become accidental migration infrastructure.

Consequences:
- Runtime app, Alembic, tests, and seed logic all read DB path from the same settings layer.
- Seed logic stays separate from migrations.

## DR-004: Backup Before Migration

Decision: before migration, copy an existing non-empty SQLite DB to `data/backups/`.

Rationale:
- A bad local migration is a higher-risk failure than a failed first boot.

Consequences:
- Empty or missing DB files do not get backups.
- Backup filenames include UTC timestamp and `.pre-migration`.

## DR-005: No Remote Player Link In MVP

Decision: MVP player display is a local `/player` tab/window meant for fullscreen, tab sharing, or Chromecast tab casting.

Rationale:
- Chrome/Meet already support tab sharing and tab audio.
- Remote player URLs imply a different transport and threat model.

Consequences:
- No relay, WebRTC, TURN, or public campaign URL in MVP.
- Audio remains a future consideration for player-facing tab sharing.

## DR-006: Singleton Runtime Context

Decision: active campaign/session/scene state lives in one `app_runtime` row with `id = "runtime"`.

Rationale:
- Myroll is currently a personal local tool, not a multi-workspace service.
- Frontend bootstrapping needs one clear active context.

Consequences:
- The database enforces the singleton with primary key plus `CHECK (id = 'runtime')`.
- Runtime activation endpoints are transactional.
- Failed activation must leave runtime unchanged.

## DR-007: Runtime Activation Uses Action Endpoints

Decision: activate campaign/session/scene through action endpoints rather than raw runtime snapshot writes.

Rationale:
- Activation has domain semantics: setting a scene also sets its campaign and linked session.
- Command-like endpoints keep implicit consistency logic on the backend.

Consequences:
- Activation endpoints return the current runtime response body.
- `activate-session` preserves active scene only when the scene belongs to that session.

## DR-008: API Error Envelope

Decision: public API errors use a standard envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed",
    "details": []
  }
}
```

Rationale:
- The frontend should not special-case FastAPI's default `detail` response shape.
- Validation, not-found, and safe database errors need one stable contract.

Consequences:
- FastAPI validation errors are translated.
- HTTP exceptions are translated.
- SQLAlchemy integrity errors are translated to a safe generic database error.

## DR-009: Persistent Scoped Workspace Widgets

Decision: GM cockpit layout is stored in backend `workspace_widgets`, not browser storage.

Rationale:
- Widget position is part of the durable local workspace experience.
- Layout persistence should survive browser cache clearing.
- Scoping needs to exist before scene-specific layouts arrive.

Consequences:
- Slice 3 uses `scope_type = "global"` and `scope_id = null`.
- Future campaign or scene layouts should reuse the same `scope_type` and `scope_id` primitive.
- Widget `config_json` must remain a valid JSON object and is returned as parsed `config`.
- Drag and resize persist on stop, not on every pointer movement.

## DR-010: Canvas Shell Before Full Canvas Domain

Decision: build a positioned widget workspace first, without pan/zoom, minimap, snap guides, or map-domain canvas behavior.

Rationale:
- The first frontend must prove the current backend loop: status, create, browse, activate, persist layout.
- Map and fog canvas behavior is a separate product domain with stricter rendering and public/private safety requirements.

Consequences:
- `/gm` is a cockpit surface now.
- Map display stays placeholder-only until its asset/map/player-display slice exists; as of Slice 6 it is functional.
- The workspace canvas is an organization layer, not a map engine.

## DR-011: Placeholder Widget Policy

Decision: cockpit placeholders are allowed only when they are visibly disabled and expose no fake controls.

- The layout should communicate the intended run-focused GM operating shape without pretending unfinished domains work.
- Fake controls create incorrect product expectations and misleading tests.

Consequences:
- Placeholder widgets document their future slice ownership.
- Current placeholder kinds are `party_tracker`, `combat_tracker`, and `dice_roller`.
- A placeholder must become functional only when its backend/domain slice exists.

## DR-012: Visual E2E Is Required For UI Slices

Decision: frontend slices require Playwright browser tests with screenshots, not only DOM/unit tests.

Rationale:
- The GM cockpit and player display are visual operating surfaces.
- DOM assertions can pass while layout, refresh timing, or degraded states are visibly wrong.
- Playwright already caught Slice 3 selection/reload races that unit tests did not cover.

Consequences:
- UI slices should include Playwright coverage for happy path, refresh/reconnect, and degraded states.
- Screenshots are written to `artifacts/playwright/`.
- DOM-only test coverage is insufficient for `/gm` and `/player` acceptance.

## DR-013: Player Display Runtime Is Backend Truth

Decision: active public presentation state lives in singleton `player_display_runtime`, not in browser transport or the future `display_states` history table.

Rationale:
- `/player` must recover after refresh/reconnect.
- Browser windows and channels are unreliable coordination surfaces.
- Public display state needs a separate truth from private GM runtime.

Consequences:
- `player_display_runtime.id` is constrained to `player_display`.
- `mode` is constrained to the implemented public display modes: `blackout`, `intermission`, `scene_title`, `image`, `map`, `text`, and `party`.
- `show-scene-title` reads from `app_runtime` when needed but never mutates it.
- Existing `display_states` remains reserved for future presets/history.

## DR-014: Browser Display Transport Is Notify-Only

Decision: `postMessage` and `BroadcastChannel` carry only heartbeat and changed-state notifications.

Rationale:
- Backend state should win.
- Browser messages should not become accidental public display payloads.
- `/player` should fetch the same sanitized public state after every notification.

Consequences:
- Transport messages include namespace, type, display window ID, revision, identify revision, and sent timestamp.
- Transport messages never carry title, subtitle, scene names, campaign names, or payload content.
- `/player` calls only public display endpoints.
- If refetch fails after a successful public state, `/player` keeps the last known state and marks reconnecting without replacing content.

## DR-015: Asset Blobs Are Managed Content-Addressed Files

Decision: imported image bytes are copied into `data/assets/` under content-addressed relative paths; SQLite stores metadata and the managed storage key.

Rationale:
- Asset files need to be portable with the local data directory.
- Uploaded files must not leave hidden dependencies on Desktop, Downloads, or external folders.
- Server-path import was removed after security review; uploads are the supported user-consent boundary.
- Duplicate image bytes should not waste storage, but repeated imports may still be separate asset records.

Consequences:
- Browser upload copies bytes into managed storage.
- The public API does not accept arbitrary local source paths as asset import input.
- Duplicate checksums may share `relative_path`, while asset IDs remain distinct.
- Export/backup can later package SQLite plus `data/assets/` without path archaeology.

## DR-016: Image Metadata Comes From Backend Validation

Decision: backend image import does not trust client MIME type, extension, filename, width, height, or other client metadata.

Rationale:
- Browser-provided metadata is advisory and unsafe.
- The backend must know the actual image format and dimensions before storing public-displayable assets.
- Large compressed images can create memory pressure after decode.

Consequences:
- Pillow validates PNG, JPEG, and WebP.
- Image MIME type, extension, width, and height are derived from the decoded image.
- Import enforces both byte-size and decoded-pixel limits.
- Decompression bomb warnings/errors are rejected.
- Blob writes are atomic: temp file first, final content-addressed path second.

## DR-017: Player Display Asset Blob Endpoint Is Active-State Scoped

Decision: `/api/player-display/assets/{asset_id}/blob` serves only the active public image/map asset referenced by `player_display_runtime`.

Rationale:
- `/player` needs image/map bytes, but the endpoint must not become a generic asset server.
- Public display should expose only the currently projected public state.

Consequences:
- Private assets are not served.
- Public but inactive assets are not served.
- Missing blobs and invalid storage paths return standard error envelopes without absolute filesystem paths.
- Player display image/map payloads contain only public-safe metadata and a relative public blob URL.

## DR-018: Scene Maps Enforce One Active Map Per Scene

Decision: scene map assignment supports multiple maps per scene, but exactly one active scene map is allowed per scene.

Rationale:
- A scene may need alternate map versions or phases.
- GM preview and later fog/token state need one unambiguous active scene map.
- The invariant is important enough to enforce in SQLite, not only in UI logic.

Consequences:
- `scene_maps` has a partial unique index on `scene_id` where `is_active = 1`.
- Activation is transactional: clear active maps for the scene, flush, then set the selected map active.
- Assignment with `is_active = true` uses the same activation helper as the explicit activate endpoint.
- `show-map` does not activate maps; publishing and GM scene-map state remain separate operations.

## DR-019: Map Renderer Accepts Sanitized Render Props

Decision: the shared map renderer consumes sanitized `MapRenderPayload` props, not raw backend records or ORM-shaped private data.

Rationale:
- `/player` must render only public display state.
- GM preview can share rendering code without sharing private backend object shapes.
- The public/private boundary should remain visible in the frontend type layer before fog and tokens add more hidden state.

Consequences:
- GM preview converts `SceneMap` records into render props before rendering.
- `/player` converts `player_display_runtime.payload` into render props before rendering.
- Browser transport remains notify-only and never carries map titles, asset metadata, grid settings, or payload content.
- Missing blobs/assets render intentional unavailable states, not silent black or empty map success.

## DR-020: Square Grid Calibration Before Fog And Tokens

Decision: Slice 6 supports square grid calibration only, stored on campaign maps and optionally shown per scene-map/player projection.

Rationale:
- Fog and token geometry need a map coordinate foundation.
- Square grids are enough for the MVP map display loop.
- Hex grids, pan/zoom, measuring, and token snapping would expand the scope before the public map pipeline is proven.

Consequences:
- Grid size is bounded and grid offsets must be finite.
- Grid color is normalized to safe `#RRGGBB`; opacity is bounded to `0..1`.
- Scene-map player settings decide whether the grid is public-visible and how the map fits on `/player`.
- Hex grids, pan/zoom, token snapping, measuring, and line-of-sight remain deferred.

## DR-021: Fog Masks Are Scene-Map Visibility State

Decision: manual fog lives as one durable internal mask per scene map, not as an Asset Library record or browser-only canvas state.

Rationale:
- Fog is public/private visibility state for a specific scene-map assignment.
- `/player` must recover fogged map state after refresh.
- GM and player renderers need the same sanitized map payload boundary before tokens arrive.

Consequences:
- Fog masks are grayscale PNGs under managed internal storage.
- `0` means hidden from players and `255` means visible.
- Fog operation coordinates are intrinsic map pixels.
- Fog operation commits persist the mask, increment fog revision, and republish player display only when the same scene map is currently projected.
- Public fog mask bytes are served only when referenced by the current active `player_display_runtime` map payload.
- Browser transport remains notify-only and never carries fog payloads, mask URLs, or mask bytes.

## DR-022: Token Coordinates Use Map-Intrinsic Center Points

Decision: token `x/y` values are center points in intrinsic map pixel coordinates. Token `width/height` are rendered size in intrinsic map pixels, and rotation is around token center.

Rationale:
- Fog visibility and token placement need one stable coordinate convention.
- CSS transform origins, top-left positioning, and device pixel ratios should not leak into persistence.

Consequences:
- GM drag/resize converts screen coordinates back into intrinsic map pixels before saving.
- `hidden_until_revealed` checks the token center point against the fog mask.
- Future snap-to-grid, measuring, and token bounds logic must preserve this convention.

## DR-023: Public Map Payload Uses One Sanitizer

Decision: public map payload generation, including tokens, must go through one centralized sanitizer.

Rationale:
- Tokens are public/private objects, not just rendered shapes.
- Hand-rolled filtering in individual endpoints would eventually leak hidden tokens, private labels, or private portrait assets.

Consequences:
- `show-map`, fog republish, and token republish all use the same payload builder.
- GM-only tokens are excluded from public payloads.
- `hidden_until_revealed` tokens are included only when the token center is revealed by fog.
- Labels appear only when `label_visibility = player_visible`.

## DR-024: Token Mutations Conditionally Republish Public Display

Decision: token create/update/delete compares the old and new sanitized public map payload for the active displayed scene map before republishing `player_display_runtime`.

Rationale:
- Public display should update live when visible token state changes.
- Private-only edits should not increment public display revision or broadcast unnecessary notifications.
- Deletes need old token state to know whether public payload changed.

Consequences:
- Token mutation responses include `player_display` only when public display changed.
- GM broadcasts notify-only transport only after a successful mutation that returns new public display state.
- Public token portrait bytes are served only while referenced by the active public payload.

## DR-025: Public Snippets Are Snapshot Records

Decision: public snippets are explicit records with their own public body, not live views or authoritative ranges over private notes.

Rationale:
- A private note can contain spoilers, prep text, and later edits that should not change what players see.
- "Create from selection" must copy selected text at that moment so the GM can review a stable public reveal before publishing.

Consequences:
- `public_snippets.note_id` is traceability only.
- Updating a note does not mutate linked snippets.
- Slice 9 does not store authoritative range pointers.

## DR-026: Text Player Payloads Are Built Only From Public Snippets

Decision: `show-snippet` builds `player_display_runtime.payload` only from `public_snippets.title`, `public_snippets.body`, and `public_snippets.format`.

Rationale:
- `/player` must never receive full private note bodies.
- The public/private boundary should be enforced in the backend payload builder, not left to frontend discipline.

Consequences:
- Text payloads do not expose `note_id`.
- `show-snippet` does not mutate app runtime, notes, snippets, scene state, or assets.
- Tests must include a private-note secret phrase that is absent from player display payloads.

## DR-027: Safe Markdown Rendering For Notes And Text Display

Decision: GM snippet preview and `/player` text mode use the same safe markdown renderer with raw HTML disabled and links rendered inert.

Rationale:
- The player display is a projection surface, not a web browser destination.
- Rendering must not make raw HTML, scripts, or unexpected navigation part of the public reveal path.

Consequences:
- Do not use `rehypeRaw`.
- Raw HTML stays disabled.
- Links are displayed as text/non-navigating content in Slice 9.

## DR-028: Entities Are System-Agnostic Typed Records

Decision: Slice 10 entities are campaign-scoped system-agnostic records with explicit kind, visibility, optional portrait asset, tags, private notes, and typed custom field values.

Rationale:
- The product should support many RPG systems and homebrew workflows before hard-coding combat/stat assumptions.
- Party cards, NPCs, locations, items, factions, and future combatants need the same flexible data primitive.

Consequences:
- Entity visibility defaults to `private`.
- Custom fields are campaign-scoped and typed, but not rules-specific.
- Custom field keys are stable lowercase slugs and field type/key are immutable after creation.
- Field values are validated JSON and only apply to configured entity kinds.

## DR-029: Party Tracker Uses An Explicit Roster

Decision: party tracker membership is persisted as an ordered roster, not inferred from all public PCs.

Rationale:
- A campaign can contain retired PCs, guest PCs, NPC companions, or private test entities.
- Public party projection should be a deliberate GM-curated card set.

Consequences:
- There is one party tracker config per campaign.
- Slice 10 roster accepts `pc` entities only.
- Card fields are separately ordered through `party_tracker_fields`.
- `party_tracker_fields.public_visible` controls which selected fields are eligible for player projection.

## DR-030: Public Party Projection Uses A Strict Sanitizer

Decision: `show-party` builds public party payloads only through a sanitizer over party config, roster entities, and selected public fields.

Rationale:
- Entity records contain private notes, tags, and fields that should never reach `/player`.
- Public projection must stay explicit and inspectable like map, token, fog, and snippet payloads.

Consequences:
- Public party payload includes only roster entities with `visibility = public_known`.
- It excludes entity notes, tags, private entities, non-roster entities, and fields where `public_visible = false`.
- Portrait URLs and image field asset URLs appear only for `public_displayable` image assets.
- `/api/player-display/assets/{asset_id}/blob` serves party images only when referenced by the active public `party` payload.
- Browser transport remains notify-only and never carries entity/party payloads.

## DR-031: Token Entity References Do Not Expand Public Data Yet

Decision: Slice 10 validates optional `scene_map_tokens.entity_id` references but does not expand entity data into token public payloads.

Rationale:
- Entity data has its own public/private sanitizer and should not accidentally leak through map tokens.
- Token stat sync, labels from entity display names, health bars, and combat integration need a separate design.

Consequences:
- Token create/update rejects entity IDs from another campaign.
- Public token payload remains the Slice 8 sanitized token payload.
- Entity-driven token overlays are deferred to a later explicit slice.

## DR-032: LLM Is A Drafting Layer, Not Source Of Truth

Decision: the LLM assistant may generate summaries, ideas, snippets, entities, character sheets, token drafts, and image/map prompts, but it never mutates durable campaign state directly.

Rationale:
- Myroll's durable truth is SQLite plus managed asset blobs.
- Live D&D assistance is useful only if the GM stays in control of private/public boundaries and accepted fiction.
- Model output can be useful, wrong, spoiler-leaking, or stylistically off; applying it must be explicit.

Consequences:
- LLM responses are stored as run history and draft artifacts.
- Drafts require explicit GM apply actions before becoming notes, snippets, entities, tokens, image prompts, or assets.
- Generated public content is never sent to `/player` automatically.
- `/player` never calls LLM endpoints or receives LLM-private context.

## DR-033: Session Memory Uses Transcript Plus Structured State

Decision: live-session LLM continuity uses an append-only transcript for exact details and a bounded structured session memory record for model-facing continuity and compaction.

Rationale:
- A single late summary is too fragile for live campaign continuity.
- Exact transcript needs to remain available for details without stuffing all old turns into model context.
- D&D continuity depends on current scene, NPC motivations, secrets, clues, player decisions, and active mechanics more than full chat history.

Consequences:
- Compaction creates explicit compact boundary records.
- Model-facing context is rebuilt from compact summary, preserved verbatim tail, and structured attachments.
- Tail selection must not split dice adjudication, tool results, rules lookups, combat rounds, or active scene starts.
- Session memory is inspectable and bounded.

## DR-034: LLM Context Packages Must Be Previewable And Scoped

Decision: every LLM run is built from an explicit context package selected by the GM, with a preview of what campaign/session/scene data will be sent.

Rationale:
- Some models may be remote, and private GM content should not be sent accidentally.
- Myroll already enforces strict public/private boundaries for player display; LLM context needs the same discipline.
- Different assistant tasks require different context scopes: public recap, GM-only prep, entity drafting, image prompt drafting, or contradiction checking.

Consequences:
- Prompt templates declare allowed context modes.
- Public-safe workflows use public-known data only.
- GM-private workflows may include notes, secrets, hidden tokens, unrevealed clues, and private entities only when explicitly selected.
- LLM run history stores the selected context snapshot and prompt template metadata.

## DR-035: Generated Images Enter Through Asset Validation

Decision: LLM/diffusion image workflows produce prompt records and generated files, but any generated image must enter Myroll through the existing Slice 5 asset import/validation pipeline.

Rationale:
- Image generation output is still untrusted bytes.
- The product already has validated metadata, managed blob storage, checksums, visibility, and public-display gating.
- Bypassing the asset pipeline would weaken public display and backup/export guarantees.

Consequences:
- Diffusion prompts and negative prompts can be first-class draft artifacts.
- Generated images default private.
- Marking generated images public-displayable remains an explicit GM action.
- Public image/map/token use still depends on active player-display payload references.

## DR-036: Public Initiative Visibility Is Explicit Combat State

Decision: public initiative projection is gated only by `combatants.public_visible`, not by linked entity visibility or linked token visibility.

Rationale:
- A visible token or public-known entity should not automatically reveal turn order participation.
- Combat reveal timing is table-state, not a direct consequence of map/entity public state.
- Entity/token visibility can be useful as a creation-time default, but it must not become a live binding.

Consequences:
- Linked entity/token visibility may seed `public_visible` when creating a combatant.
- After creation, changing entity/token visibility does not change initiative projection.
- Player initiative payloads include only combatants with `public_visible = true`.

## DR-037: Combat Conditions Are Private, Public Status Is Curated

Decision: `conditions_json` stores GM/private combat state, while `public_status_json` stores bounded player-facing status labels.

Rationale:
- Some combat state is safe to reveal, such as "Blessed".
- Other state is intentionally hidden, such as secret charm, delayed effects, or GM-only notes.
- Arbitrary nested JSON would quietly become a mini content system and increase leak risk.

Consequences:
- `public_status_json` accepts only strings or small `{ label }` objects.
- `conditions_json`, HP, AC, temp HP, and combat notes never enter public initiative payloads.
- `/player` initiative mode renders only the sanitized public status list.

## DR-038: Initiative Projection Uses A Strict Sanitizer

Decision: `show-initiative` builds `player_display_runtime.payload` through a public initiative sanitizer rather than exposing raw encounter or combatant records.

Rationale:
- Combatant rows contain private mechanics and GM notes.
- Public initiative needs current turn/order without revealing HP, AC, hidden enemies, tags, conditions, or private entity data.
- The display contract should stay consistent with maps, tokens, snippets, and party cards.

Consequences:
- Public initiative payload includes encounter ID, round, active combatant ID, and sanitized combatant rows.
- Portrait URLs appear only for public-displayable image assets referenced by the active payload.
- `/api/player-display/assets/{asset_id}/blob` serves initiative portraits only while referenced by active `initiative` display state.
- `show-initiative` does not mutate encounter turn state.

## DR-039: Scene Activation Is Private GM Context

Decision: `activate-scene` updates the GM runtime context only and never mutates `player_display_runtime`.

Rationale:
- A GM often needs to focus notes, maps, encounters, and entities before revealing anything to players.
- Automatic public display mutation during scene activation creates accidental reveal risk.
- The product invariant is that public presentation changes are explicit GM actions.

Consequences:
- Scene activation can update `app_runtime.active_scene_id` and GM cockpit focus.
- `/player` remains unchanged after private scene activation.
- Tests must compare `player_display_runtime.updated_at` before and after `activate-scene`.

## DR-040: Scene Display Staging Requires Explicit Publish

Decision: scene context stores staged public display intent, but only `POST /api/scenes/{scene_id}/publish-staged-display` mutates public display state.

Rationale:
- Staging lets the GM prepare the next reveal without changing what players see.
- Publish readiness depends on mode-specific validation, such as active map availability, linked snippet selection, or active encounter presence.
- A single publish action creates a clear UI and audit boundary.

Consequences:
- `staged_display_mode = none` is rejected on publish.
- `public_snippet` publish requires the staged snippet to be explicitly linked to the scene.
- `active_map` and `initiative` publish reuse the existing map and initiative display paths.
- GM broadcast notifications happen only after successful backend publish.

## DR-041: Scene Context Reuses Public Sanitizers

Decision: scene context APIs are GM-private, and staged publish calls existing player-display serializers/sanitizers instead of serializing scene context directly.

Rationale:
- Scene context can include private notes, entity links, GM notes, and combat state.
- The public/private boundary already exists in map, snippet, initiative, and player-display display builders.
- Reusing those paths avoids a second leak-prone serialization layer.

Consequences:
- Scene context responses are never consumed by `/player`.
- Private notes, entity fields, combat notes, hidden combatants, and GM-only links cannot enter player payloads through scene context.
- Adding new staged modes later requires wiring to the relevant existing public display sanitizer.

## DR-042: Scene-Aware Widgets Keep Global Workspace Layout

Decision: Slice 12 keeps the workspace layout global while widgets gain selected-scene focus and filters.

Rationale:
- Scene-scoped layouts are useful later, but would add layout migration and user-model complexity now.
- The current need is orchestration: focus the existing tools around the active scene.
- Global widget layout remains stable during live sessions.

Consequences:
- `scene_context` coordinates scene links, active encounter, and staged display.
- Notes and combat widgets can react to selected/active scene.
- No scene-scoped workspace layout or automatic widget rearrangement is part of Slice 12.

## DR-043: Export Archives Package SQLite Plus Managed Assets

Decision: Slice 13 exports a local `.tar.gz` archive containing a SQLite snapshot, the managed `assets/` tree, and a `myroll-export.json` manifest with file sizes and checksums.

Rationale:
- SQLite is the durable source of truth for structured data.
- Managed filesystem blobs are required for images, maps, portraits, and fog masks.
- A manifest makes restores and future integrity checks inspectable without inventing a database-specific export format.

Consequences:
- Export archives are named `myroll.<timestamp>.export.tar.gz`.
- `.tmp` files are excluded.
- Archive paths are validated during restore to prevent path traversal.
- Export archives are local convenience packages, not encrypted vaults.

## DR-044: Restore Is Offline And Targets A New Data Directory

Decision: restore is script-only in Slice 13 and writes into a target data directory, refusing non-empty targets unless `--force` is supplied.

Rationale:
- Live in-place restore can destroy the active campaign state and complicate open DB handles.
- The safest portable workflow is export, restore elsewhere, then start the app with `MYROLL_DATA_DIR`/`MYROLL_DB_PATH` pointed at the restored directory.
- A script keeps the UX honest until restore semantics are battle-tested.

Consequences:
- No GM UI restore button in Slice 13.
- `scripts/restore_export.sh` validates archive paths and restores DB/assets offline.
- The restore script prints the env command needed to start from restored data.

## DR-045: Public Demo Data Is Original And Public-Safe

Decision: committed demo data and generated asset names use public-safe original names. Local display-name overrides live only in ignored private mapping files.

Rationale:
- The demo should be shareable with non-Bulgarian users.
- A public repo/demo should not smell like borrowed campaign IP.
- The user's private table can still use local display names locally without pushing them into committed fixtures.

Consequences:
- `demo/local/name-map.example.json` is committed as a safe template.
- `demo/local/name-map.private.json` and optional private manifests are ignored.
- Demo reset applies private display-name overrides only when the local ignored map exists.
- Public/demo exports should be generated without the private map.

## DR-046: Generated Demo Assets Stay Small And Enter Through The Existing Asset Pipeline

Decision: Slice 13 commits only a small generated dark-fairytale demo image pack, and demo reset imports those files through the existing image validation/managed-storage pipeline.

Rationale:
- The demo needs real visual material for maps, portraits, and handouts.
- Large binary packs would bloat the repo and make day-to-day development slower.
- Generated images should still be treated as untrusted bytes and validated like uploads/imports.

Consequences:
- Generated assets live under `demo/assets/generated/lantern_vale_chronicle/`.
- The manifest records stable asset keys, prompts, roles, default visibility, and intended scene/entity usage.
- Imported demo blobs are copied into the active demo data dir under managed content-addressed paths.
- Git LFS remains deferred unless the pack size becomes a real problem.

## DR-047: Default GM UX Uses Focused Surfaces, Floating Canvas Remains Advanced

Decision: `/gm` is now a docked overview with focused GM workbench routes, while the original draggable/resizable widget canvas remains available at `/gm/floating`.

Rationale:
- The full cockpit outgrew a single laptop viewport once maps, fog, tokens, notes, party, combat, scene context, player display, and storage all became real.
- Map/fog/token work needs a large dedicated surface, not a small floating widget.
- The floating canvas remains valuable for power users and custom situational layouts, so it should not be removed.

Consequences:
- `/gm` is the default laptop-friendly overview.
- `/gm/map`, `/gm/library`, `/gm/actors`, `/gm/combat`, and `/gm/scene` are focused surfaces.
- `/gm/floating` preserves persistent `workspace_widgets` drag/resize behavior and continues to be covered by regression tests.
- Future UI work should prefer focused surfaces for dense workflows and reserve floating panels for contextual overlays or advanced custom layouts.

## DR-048: Generated Battle Map Packs Use Manifest And Category Grid Contracts

Decision: generated battle-map packs define tactical scale through manifest/category metadata, and Myroll imports bundled curated maps as normal validated `map_image` assets rather than inferring scale from prompts or image content.

Rationale:
- Diffusion output can drift in perceived scale even when the prompt asks for tactical maps.
- A deterministic category key plus grid contract gives the UI a stable way to overlay a live grid.
- Baked grids in generated images are brittle and make player-facing rendering harder to control.
- Generated files should still enter Myroll through the existing image validation and managed-storage boundary.

Consequences:
- Raw ComfyUI output packs stay external provenance artifacts; `myroll_battle_maps_production_v1/manifest.json` is the app-facing import source.
- Each generated category directory owns `grid.cols`, `grid.rows`, `grid.pxPerCell`, `grid.offsetX`, and `grid.offsetY`.
- Each accepted production asset also carries the same authoritative `asset.grid` contract in the pack manifest.
- Importers must validate actual image dimensions against the category grid contract before creating maps.
- Myroll should set map grid size from the contract and render the grid live.
- The first production pack is committed as an immutable bundled asset-pack version and copied into managed storage when added to a campaign.

## DR-049: Pack Import Is Separate From User-Facing Asset Import

Decision: bundled static asset-pack registration and curated production pack import are separate from user-facing asset import. Bundled packs ship with the app and auto-register; local admin/development import may read an explicitly configured manifest path; user-facing asset import must keep an explicit user-selected file boundary.

Rationale:
- Myroll previously removed public `source_path` import after security review.
- A trusted local manifest importer is useful for curated internal packs, but exposing arbitrary filesystem paths through HTTP would re-open the wrong product boundary.
- Users still need practical bulk import for downloaded maps, local drawings, token art, and handouts.
- Built-in maps should be available after installation without asking the user to import the same static pack manually.

Consequences:
- Bundled pack registration reads `manifest.json`, validates relative paths, checksums, dimensions, and category metadata, then exposes read-only catalog entries.
- The first production pack may be committed as an immutable bundled asset version to avoid separate artifact-storage infrastructure.
- Keep a small representative fixture pack for tests even if the full pack is committed.
- If repository size or update frequency becomes painful, move pack blobs to Git LFS, release assets, or another artifact store without changing the manifest/catalog contract.
- User-facing import uses browser upload now and may later use a directory picker only after explicit user selection.
- Every imported file, including generated maps and future token packs, goes through backend image validation before becoming an asset.
- External pack directories are never served directly by player-display blob endpoints.
- Campaign use in v1 copies bundled blobs into managed storage. A later read-only bundled blob source is acceptable only if player-display blob scoping and export semantics stay explicit.

## DR-050: Gridless Map Calibration Uses Live Grid Size And Offsets

Decision: gridless battle maps are calibrated by adjusting live grid size and offset settings, exposed through fast GM resize/nudge controls, rather than by editing the image or moving fog/token coordinate space.

Rationale:
- The production maps are intentionally gridless.
- Fog masks and token coordinates already use intrinsic map pixels and should remain stable.
- Size stepper controls plus a four-direction nudge UI are faster for the GM than numeric-only fields, but the persistence primitive should stay simple.

Consequences:
- GM map-workbench resize controls update `grid_size_px`.
- GM map-workbench nudge controls update `grid_offset_x` and `grid_offset_y`.
- Fine/coarse resize, nudge, and numeric controls can share the existing `PATCH /api/maps/{map_id}/grid` behavior.
- Player grid visibility remains a scene-map setting and does not expose the GM calibration grid unless explicitly enabled.
- Future pan/framing features must stay separate from tactical grid calibration.

## DR-051: LLM Proposals Are Ephemeral Until Canonized

Decision: LLM-generated options, alternatives, hooks, complications, and creative variants are proposal history until the GM explicitly selects, edits, and canonizes them. Future normal LLM context uses the selected/canonized state, not the full brainstorm set.

Rationale:
- A GM often asks for multiple options, chooses one, and then runs the scene from that choice.
- If all generated options remain in model context as equal text, rejected branches can pollute future continuity and cause the assistant to blend incompatible ideas.
- Myroll's value is campaign-aware assistance under GM control, not model authorship of the campaign.
- The existing draft/apply boundary is necessary but not specific enough for option-generating workflows; proposal lifecycle and canonization need first-class state.

Consequences:
- Option-generating prompts should request structured output with stable option IDs and proposed canon deltas where the provider supports it.
- Proposal sets and options are persisted with statuses such as proposed, selected, rejected, saved_for_later, superseded, and canonized.
- Selecting/adopting an option creates a planning marker for explicit GM review; it does not apply proposal body text as canon.
- Rejected options are retained for audit and explicit recall, but are excluded from normal creative generation context.
- Saved-for-later options may enter an idea bank, but they are not active campaign truth.
- Exact recall and context packaging must prefer canonized/approved state over raw proposal history.

2026-05-04 implementation note:
- Direct proposal-body canonization remains deferred.
- A selected proposal option by itself is not eligible for normal future context.
- The shipped bridge is planning marker -> later played evidence -> GM-accepted memory; accepted memory carries future canon context, while proposal/marker text stays provenance.

## DR-052: Campaign Objects Are GM-Owned Manual Primitives

Decision: campaign objects such as NPCs, settlements, factions, quests, and character hooks are first-class Myroll records owned by the GM. The LLM may prefill forms, suggest field updates, draft related content, and summarize evidence into those fields, but object creation and updates remain explicit GM UI actions.

Rationale:
- A GM needs deterministic campaign continuity that is searchable and editable without a model call.
- NPC continuity depends on concrete facts such as voice, appearance, last interaction, promises, quests given, relationship state, secrets, and source evidence.
- Treating model output as object creation would blur the boundary between useful assistance and campaign authorship.
- The product should spare the GM from writing exhaustive notes while still keeping the GM in control of what becomes durable campaign state.

Consequences:
- NPC cards and similar records must be usable as local primitives before their LLM workflows are considered complete.
- NPC records may link an optional portrait/image asset, but portraits are not required for continuity.
- NPC portrait assets may come from shipped/bundled packs or GM import, and imported/generated portraits must pass through the existing asset validation/import pipeline before linking.
- LLM-generated NPC, settlement, faction, quest, or character hook content is a prefill/suggestion/draft until the GM saves it.
- Existing object records are the preferred source for future context packages and exact recall.
- If a first-class object type is missing, the roadmap should add that primitive rather than letting the LLM workflow hide the absence behind prompt text.

## DR-053: Quick NPC Uses A Shipped Static Seed Library

Decision: Myroll should provide a low-latency Quick NPC workflow backed by a curated shipped static library of prewritten minor NPC seeds, not by a runtime model call.

Rationale:
- During live play, the GM often needs an immediate name, origin, voice cue, and small hook for an unexpected soldier, guard, merchant, villager, or passerby.
- Waiting for an LLM call during that table moment is too slow and unreliable for a run-mode shortcut.
- A static library can be filtered, drawn instantly, used offline, and copied into durable campaign state when the GM chooses to keep the NPC.
- Quick NPCs should reduce improvisation friction without making every throwaway character a large prep task.

Consequences:
- Quick NPC seeds are app-provided source material until the GM chooses "Use as NPC" or equivalent.
- Using a seed copies it into a GM-owned NPC record or prefilled NPC form so campaign continuity is local and editable.
- The global seed catalog is not campaign truth and should not be mutated by normal campaign play.
- Seeds may carry D&D race/species labels and male/female gender metadata for immediate fantasy-table usability, but they should not include rules mechanics, stat assumptions, or system automation.
- Quick NPC records should remain useful without portraits, but may optionally link bundled/imported/generated portrait assets through the existing asset pipeline.
- The library should cover broad reusable NPC types such as guards/soldiers, commoners, merchants, artisans, officials, criminals, scholars, priests, travelers, wilderness locals, sailors, cultists, and weird strangers.
- Generated portrait packs are enrichment over the seed catalog, not the product source of truth.
- Portrait candidates map back to seeds through `sourceSeed.id` and may have multiple generated variants per seed.
- Manual or VLM-assisted curation should select accepted variants and flag artifacts, race/gender mismatches, and species-specific failures before portraits become default UI choices.
- Myroll must remain fully usable when only the bundled seed JSON exists and no portrait pack has been imported.

2026-05-02 implementation note:
- Static catalog v1 exists at `bundled/quick_npc_seeds/quick_npc_seeds.json` as a JSON array of 300 compact seeds, with 25 seeds in each requested broad type and race/gender/name alignment baked into every seed.
- This is content-only delivery; future integration should validate the static schema and preserve the copy-into-GM-owned-NPC boundary.

## DR-054: Scribe Canon Writes Go Through GM-Accepted Memory

Decision: Scribe turns played evidence into durable canon only when the GM accepts a memory candidate into campaign memory.

Rationale:
- LLM output is useful draft material, but it is not campaign truth.
- Planning markers are GM intent/provenance, not evidence that something happened.
- Proposal bodies can be attractive prose, but letting them become canon directly would contaminate future context with unplayed branches.
- The GM needs a single review point where evidence, wording, and canon status are visible before future context changes.

Consequences:
- `session.build_recap` is the only LLM task that may produce linked canonization candidates in the shipped Scribe spine.
- A planning marker can be canonized only through later played evidence plus `Accept into Memory`.
- Accepted memory entries carry future canon context; canonized marker/proposal text remains GM-private provenance.
- `/player` state stays unchanged unless an existing explicit publish action is used.

## DR-055: Player-Safe Is Eligibility, Not Publication Safety

Decision: `public_safe=true` means a source is eligible for public-safe context; it is not proof that the text is safe to publish.

Rationale:
- Text can leak through implication, timing, phrasing, or combinations of otherwise harmless facts.
- Deterministic warning scans can catch obvious phrases and private references, but they cannot prove semantic safety.
- Public snippets are GM-approved public artifacts by convention, not Scribe-verified safe text.

Consequences:
- Player-safe LLM drafts never auto-publish.
- GM review and existing publish actions remain the only path to `/player`.
- LLM-sourced snippets require warning scan/ack when applicable, but warning scans remain review aids.
- Snippet provenance, warning metadata, run IDs, prompts, and Scribe state are stripped from player payloads and default exports.

## DR-056: Real-Provider Journey Checks Separate Contracts From Review Signals

Decision: real-provider and synthetic Scribe journey reports distinguish backend contract checks, model behavior, and human-review signals.

Rationale:
- Local model output is stochastic and prose quality is partly a GM judgment.
- Treating every missing anchor, slot drift, or awkward wording as a backend failure would create noisy tests and weaken useful coverage over time.
- Backend safety boundaries should be deterministic and structural: context exclusion, preview freshness, evidence refs, canonization transactions, and `/player` isolation.

Consequences:
- Synthetic matrix reports can flag prose/anchor/slot issues for human review without failing backend contract sections.
- The recap verifier is opt-in/off by default unless future measured results justify changing that default.
- Prompt examples and repair discipline are preferred before adding more verifier calls to the normal path.

## DR-057: Advisory Language Rules Are Data, Not Safety Contracts

Decision: language-specific phrase checks live in bounded bundled rule packs and produce advisory warnings only.

Rationale:
- Regex or phrase matching over GM-authored text is not semantic understanding.
- The real Scribe invariant is structural: played events, planning intent, proposal drafts, public-safe sources, and player payloads have different lanes and policies.
- Language coverage is unbounded across English, Bulgarian, code-switching, RTL scripts, and future GM styles.

Consequences:
- Hard validation must pass with empty and counterfactual phrase packs.
- Recap evidence rejection depends on source lane, known source IDs, and quote validity, not on language-specific phrase content.
- Public-safety phrase warnings are advisory; private-reference/source-policy checks stay separate.
- V1 ships bundled JSON rule packs only. Campaign overrides, import/export, and GM editing UI are deferred.

## DR-058: Structured LLM JSON Gets Bounded Syntax Repair Before Model Repair

Decision: structured Scribe tasks first attempt strict JSON parsing, then a small local syntax repair for malformed quote characters inside JSON string values, before escalating to an LLM repair child run. Parsed model output normalizes double-quote glyphs to ASCII double quotes for consistent GM-visible copy/paste behavior.

Rationale:
- Real-provider Bulgarian Scribe runs exposed a narrow failure mode where the model produced JSON-looking output with typographic opening quotes and an unescaped ASCII closing quote inside prose, for example a ship name inside `bodyMarkdown`.
- This is a syntactic serialization problem, not a campaign-safety or evidence-semantics problem.
- A bounded local repair is cheaper and more predictable than asking the model to repair the same malformed text when the model may repeat it exactly.

Consequences:
- Structural JSON delimiters remain ASCII quotes; non-delimiter ASCII quotes encountered inside a JSON string are repaired so the payload can be parsed.
- Parsed model string values normalize common double-quote glyphs (`„`, `“`, `”`, `«`, `»`, and related variants) to ASCII `"`. Single quotes and apostrophes are left alone.
- The repaired result still goes through the same schema, evidence-ref, lane, and canon/public-safety validation. Local syntax repair never authorizes partial output.
- Default payload retention remains metadata-only. Debug payload retention can be enabled explicitly for local forensic runs.

## DR-059: Scribe Context Packages Use Corpus-Backed Admissible Evidence

Decision: Scribe LLM context preview, reviewed context packages, freshness checks, and rendered provider prompts use the same corpus-backed admissibility bundle.

Rationale:
- LLM-5a made recall policy-aware, but route-local context builders could still assemble dynamic evidence through separate policy paths.
- The real contract surface is the rendered provider prompt, not only the preview UI or `source_refs_json`.
- A future Evidence Board should visualize the actual evidence pipeline, not a parallel inspection model.

Consequences:
- Dynamic Scribe evidence/history/planning refs come from derived `scribe_corpus_cards`.
- Synthetic campaign/session/scene refs are scope framing only and cannot be cited as memory-candidate evidence.
- Prompt renderers section sources by claim role so canon memory, reviewed summaries, played evidence, GM notes, planning intent, and public artifacts stay distinct.
- Public-safe context metadata is allowlist-built and must not expose private excluded source details.
- Full Evidence Board UX, vectors, embeddings, and semantic graph edges remain deferred.

## DR-060: Played-Branch Outcome Linkage Uses Structural Metadata

Decision: deterministic supplemental linkage from a played capture to an active planning marker requires explicit structured source metadata, not natural-language phrase matching.

Rationale:
- Real-provider matrix runs showed that local models can occasionally omit `relatedPlanningMarkerId` even when the played capture names the chosen marker.
- Inferring "the table chose option N" from phrase lists such as "followed option", "избра вариант", or table-specific shorthand would create an unbounded language/style ontology.
- The durable invariant is source/lane/provenance structure, not the GM's wording.

Consequences:
- The deterministic supplement only runs for transcript refs marked with the structural source `played_branch_outcome`, plus exact active marker title match and normal campaign/session/scope checks.
- Ordinary typed or dictated captures that merely mention a marker title do not create linked candidates.
- The supplement creates only a memory candidate draft with visible `deterministic_planning_marker_candidate` normalization warning. It does not canonize anything; GM `Accept into Memory` remains the only canon write.
- Synthetic matrix product-quality warnings are allowed to remain review signals once backend contracts, model linkage checks, JSON normalization, and `/player` boundaries pass.

## DR-061: Adventure-As-Written Is A Separate GM-Private Foresight Layer

Decision: written adventures, imported modules, and long-form GM prep documents are modeled as adventure-as-written source material plus GM-private foresight artifacts, not as campaign canon or played evidence.

Rationale:
- Many DMs run from published or homebrew modules rather than pure freestyle notes.
- Next-session prep needs to compare what the module says with what actually happened at the table.
- A module can be useful guidance while still being wrong for this campaign after the players diverge from it.
- Copyrighted adventure PDFs can be used locally for structure research and private GM import, but committed fixtures must be either original synthetic adventure text or verified permissively licensed adventure text with attribution.

Consequences:
- Adventure import/spine/progress cursor is a separate slice before next-session prep packets.
- This slice must be implemented as smaller sub-slices: source import, Spine, Dependency Cards/review, then progress/prep eligibility.
- Adventure cards use a distinct lane/claim role such as `adventure_source` / `adventure_as_written` and remain GM-private.
- `Adventure Foresight` is the umbrella term for Adventure Spine summaries, Dependency Cards, Dependency Suggestions, and Divergence Candidates. It is prep guidance, not campaign evidence.
- Adventure imports have lifecycle state: `imported`, `reviewed`, `established`, `quarantined`, or `failed`. Only established sources are eligible for prep context by default.
- Adventure cards carry source location: source document, heading path, section ID, import revision, and source hash.
- Adventure import preserves extraction quality and block type. Maps, image-only pages, stat blocks, sidebars, read-aloud text, appendices, and front/back matter must not be flattened into undifferentiated prep prose.
- `Source-established`, `Spine-established`, `Dependency-reviewable`, and `Prep-eligible` are separate states. Establishing an adventure source does not make every section eligible for next-session prep.
- The adventure progress cursor is an eligibility window over current, reached, pinned next, skipped, modified, and blocked sections, not a single pointer.
- Whole-adventure ingest may create Adventure Spine summaries and Dependency Cards, but these are foresight artifacts, not prep eligibility and not campaign evidence.
- Spine/dependency generation uses bottom-up chunking from sections to chapter/part summaries to module-level Spine; never require a whole long module in one model prompt.
- Future raw adventure text is excluded from prep by default. It can enter prep only when explicitly pinned by the GM.
- Future influence normally enters prep through scoped high-level Spine context, reviewed Dependency Cards, or clearly labeled pending dependency suggestions linked to the current/pinned window.
- Dependency Cards may track setup/payoff, clue/conclusion, NPC/item/faction/location/player-knowledge assumptions, severity, direction, source/target locations, and GM payoff intent.
- V1 Dependency Card vocabulary is deliberately small: directions `seeds`, `enables`, `unlocks`, `contradicted_by_campaign`; severity `critical`, `important`, `optional`, `unknown`; payoff intent `preserve`, `adapt`, `abandon`, `defer`, `unknown`.
- `replace` remains deferred as a first-class payoff intent/action until GM usage shows it is distinct from `adapt` plus edited prep notes.
- Strong adventure-vs-campaign conflict warnings require GM-linked adventure/campaign entities or aliases in v1. Unlinked name overlaps are only `possible_divergence` suggestions.
- `possible_divergence` is a low-authority Scribe suspicion, not a claim. It cannot change progress, block prep, become critical, or enter prep as fact without GM confirmation.
- Adventure UI is dormant by default but always available through an explicit import action; a freestyle campaign can add an adventure source mid-campaign.
- A GM can copy Adventure Foresight into prep/planning, but that remains GM-mediated draft/planning. Future canon still requires played evidence and explicit memory acceptance.
- Foresight-derived prep/planning should preserve diagnostic provenance such as `adventure_foresight`, but this provenance is not an absolute taint and never substitutes for later played evidence.
- Campaign canon wins over adventure-as-written when the two conflict.
- Prep output may propose divergence resolutions, but those proposals are private editable blocks until the GM explicitly applies them.
- Markdown import is the first implementation target; Docling/PDF/OCR are pipeline options over the same serving shape, not separate evidence models.
- Raw adventure text is never eligible for `/player`, player-safe context, canon recall, or memory-candidate evidence by default.
- Public/player-safe diagnostics must not reveal adventure titles, section headings, heading paths, source IDs, or future payoff names.
- Data structures should allow multiple adventure sources per campaign even if the first UX presents one primary source.
- Dependency Cards are advisory foresight, not memory-candidate evidence.
- Myroll does not auto-resolve conflicts, auto-promote adventure text to canon, mutate campaign state from suggestions, or score the campaign by how closely it follows the book.

## DR-062: Adventure Spine Harness Is Observability Before Authority

Decision: LLM-6a-ii starts with a Spine Harness pre-slice: licensed fixture, merge contract, derived storage, and one-section summary generation only.

Rationale:
- Section-summary generation is the first place adventure source text is sent to a configured model provider.
- Whole-module Spine quality cannot be debugged if fixture conversion, storage, provider drift, and merge logic are introduced in the same slice.
- Adventure Foresight is useful only if it remains visibly advisory and non-canon while its generation path is tested.

Consequences:
- The first real fixture is text-only, verified from the primary source license, and includes attribution, source URL, exact downloaded filename, retrieval date, artifact size, SHA256, conversion notes, and excluded assets.
- `dirty.md` fixture variants are clearly marked as intentionally modified derived test artifacts, not faithful play copies.
- 6a-ii-pre may create only `section_summary` artifacts. `chapter_summary` and `module_spine` are future schema names but cannot be produced by this pre-slice.
- Spine artifacts are derived GM-private advisory records, not corpus cards, not recall material, not provider context for existing Scribe tasks, not memory evidence, and not player-safe data.
- First generation is GM-triggered and requires explicit confirmation keyed by campaign, adventure source, provider profile hash, and provider locality. Remote providers must disclose that selected adventure section text will be sent to that provider.
- Stale artifacts are unavailable regardless of review status. UI may show "reviewed, now stale", but backend eligibility checks `stale` first.
- Adventure source deletion purges Spine artifacts and redacts linked `adventure.spine.*` LLM runs down to a text-free shell. Request/response payloads, normalized outputs, source refs, hashes, headings, summary JSON, warning JSON, and specific confidence fields are removed.
- Real-provider hallucination quality is an advisory matrix/product-quality signal, not a deterministic backend contract.

## DR-063: Adventure Spine Rollups Are Maps, Not Verdicts

Decision: LLM-6a-ii builds Adventure Spine through deterministic bottom-up rollups from section summaries into rollup group summaries, optional part summaries, and a module-level map.

Rationale:
- Whole-adventure prompts are brittle, expensive, and opaque for long written modules.
- Dependency extraction should not run directly over raw imported adventure text or over an unbounded module summary.
- The product needs an auditable module-wide map before it asks harder setup/payoff questions.

Consequences:
- Rollup prompts use generated Spine artifacts only; group, part, and module prompts never include raw adventure source body.
- Internal `chapter_summary` artifacts represent rollup group summaries. They may correspond to chapters, parts, appendices, orphan groups, reference groups, or deterministic overflow groups.
- Partial coverage is metadata, not lifecycle status. A rollup can be usable only when omissions are explicit, counted, and visible.
- Current artifact semantics use `is_current` and `superseded_at`. A failed rerun must not supersede a usable current artifact; it records latest failure state until a successful rerun clears it.
- Parent rollups store included input edges and omitted planned input records, so stale propagation follows dependency records rather than parsed source-ref JSON.
- Child review, quarantine, staling, supersession, or a previously omitted child becoming usable stales affected parents in the section -> group -> part -> module direction only.
- Module Spine generation uses current usable group summaries when within cap, otherwise exact current usable part summaries for the current plan. It does not silently omit inputs, mix plans, or fall back across overflow strategies.
- Provider confirmation extends to derived rollup prompts because generated section/group summaries are still adventure-sensitive.
- Future-relevant elements in rollups are soft observations only. They cannot carry dependency-shaped fields such as `depends_on`, `unlocks`, `required_for`, `preserve`, `adapt`, `abandon`, `breaks`, or `requires`.
- Rollup artifacts remain GM-private Adventure Foresight: advisory, non-canon, non-evidence, non-player-safe, not corpus cards, not recall/context material, and not provider context for existing Scribe tasks.

## DR-064: Dependency Cards Are Conditional Foresight, Not Instructions

Decision: LLM-6a-iii creates sparse, reviewable Adventure Dependency Cards from current usable Adventure Spine artifacts. Cards are generated suggestions, not campaign truth, not prep context, and not instructions to preserve the book.

Rationale:
- Dependency extraction is the first slice where the model can invent convincing cross-module relationships, so generation must be bounded, sparse, anchored, and reviewable.
- A zero-card result and a failed dependency pass are different product states; both need durable generation-scope records even when no cards exist.
- GM intent belongs to reviewed card versions, not to transient model suggestions.

Consequences:
- Dependency generation uses deterministic scopes: group scopes use module spine, one rollup group, and section summaries inside that group; module scope uses module spine and rollup group summaries only. No raw adventure source body or all-groups prompt is used in this slice.
- Every card requires source and target anchors with Spine artifact IDs and underlying section references when available. Target-less or vague theme cards are rejected.
- Card identity is ID-based, using source, direction, source/target anchor artifact IDs, underlying section IDs, anchor role/order, and scope type. Labels and explanations are not identity.
- Generation scopes store included and omitted planned Spine inputs. Omitted or unavailable planned inputs becoming usable stales the scope and cards from that scope.
- Current suggestion/version semantics prevent reruns from flooding the GM: current unreviewed suggestions can be superseded; reviewed, dismissed, and quarantined cards remain historical; a matching reviewed card produces a linked new suggestion rather than silent overwrite.
- Suggested impact is labeled "Potential impact if true." It never changes intent, progress, prep eligibility, or future surfacing without GM review.
- Stale cards are historical/cleanup objects. They may be dismissed or quarantined, but preserve/adapt/abandon/defer intent changes require regenerated or revalidated current cards.
- Dependency Cards and `adventure.dependency.*` runs remain GM-private Adventure Foresight: not canon, not evidence, not memory-candidate support, not player-safe, not corpus recall, not provider context for existing Scribe tasks, and hidden from generic debug/history.
- Campaign-canon comparison, divergence detection, entity linking, progress cursor integration, and prep packet use are deferred.

## DR-065: Adventure Progress Is Operational State, Not Evidence

Decision: LLM-6a-iv adds a deterministic GM-managed progress overlay and prep eligibility window over Adventure Foresight. Progress is operational locality, not campaign truth.

Rationale:
- Whole-module foresight is useful only when scoped to where the table actually is.
- Progress must not become a backdoor memory/canon path. Marking an adventure section current, reached, cleared, skipped, modified, blocked, or pinned says how the GM wants to prepare, not what the party proved in play.
- This slice can be deterministic and manual-first; automatic progress suggestions would require recap/adventure matching, canon comparison, and divergence logic that belong in later slices.

Consequences:
- Progress overlays are campaign/source/section records with stage, flags, source revision/body hash, version, stale state, and GM-private audit events.
- Multiple `current` sections are allowed. Pins such as `pinned_next` and `manually_relevant` are separate idempotent records, not stages.
- Eligibility is computed, not stored as truth. Responses separate `raw_text_eligible`, `metadata_only`, `blocked_review_required`, `diagnostic_only`, and `foresight_anchor_eligible`.
- Stale progress remains visible with a stale badge, but it grants no raw adventure text eligibility.
- Local section retrieval and foresight dependency retrieval stay separate candidate sets. 6a-iv creates no context packages, rendered prompts, provider payloads, prep packets, memory entries, planning markers, or player-safe snippets.
- JIT Dependency Cards surface only when their anchors overlap sections with `foresight_anchor_eligible=true`, under strict caps and deterministic ranking. Surfacing a card does not mutate card status, intent, stale state, timestamps, or audit.
- Progress overlays, pins, events, reasons, eligibility diagnostics, and JIT selections are GM-private operational data. They are excluded from public/player APIs, generic debug/history, provider context builders, canon recall, memory-candidate evidence, and player display.
- Scribe-assisted progress suggestions, campaign-canon comparison, divergence detection, entity linking, and 6B prep packet generation are deferred.

## DR-066: Prep Context Packets Are Previewed Inputs, Not Prep Output

Decision: LLM-6B-0 persists GM-private prep context packet previews as deterministic assembly artifacts built from the current Adventure eligibility window.

Rationale:
- 6B drafting must use the exact scoped material the GM previewed. Rebuilding an equivalent-looking window later would make preview a theater prop rather than a contract.
- Packet assembly is the first consumer of Adventure Progress, Spine, and Dependency Cards, so it must prove locality, provenance, caps, and exclusions before any provider prose is allowed.
- Raw eligible adventure text can appear in a packet, which makes packet storage a second privacy-sensitive layer that must follow Adventure Source purge and cache rules.

Consequences:
- Packet APIs are GM/owner-only, campaign/source-scoped, and `Cache-Control: no-store`. Same-campaign players and cross-campaign access are rejected.
- `prep_context_packets` may store full GM-private packet detail, including raw eligible adventure text and full excluded diagnostics. Source delete/purge removes packet rows/content. Discarding hides/deactivates a packet but is not privacy deletion.
- Packet assembly uses the eligibility window as its only adventure locality input. It does not perform global adventure search, call a provider, render a prompt, create prep notes, mutate progress/canon/memory, or expose player-safe output.
- Packet buckets separate clean raw adventure text, blocked/review-required metadata, progress metadata, JIT Adventure Foresight, diagnostics, budget summary, and provenance. Blocked/review-required sections never enter the clean raw prep bucket in this slice.
- Every item has a stable packet item ID and a content class such as `raw_adventure_text`, `blocked_review_required`, `dependency_foresight`, or `diagnostic_only`.
- `packet_hash` is computed from canonical full semantic packet content after caps/truncation, including full GM-private diagnostics, provenance, exclusions, ordering, and budget decisions. Creation actor/timestamps are excluded from semantic hashes.
- Query-time hash mismatch wins over persisted status. Every packet response reports derived stale state, stale reasons, and `usable_for_6b1`; stale or discarded packets cannot be used by future draft/provider paths.
- Provider/context builders reject prep packet, packet item, and packet diagnostic refs in 6B-0. 6B-1 must explicitly unlock provider use through exact persisted packet IDs.

## DR-067: Adventure Prep Draft Blocks Consume Exact Prep Packets

Decision: LLM-6B-1 generates editable GM-private adventure prep draft blocks from one exact non-stale `prep_context_packet_id`.

Rationale:
- The first provider consumer of Adventure prep context must prove that previewed packet IDs, not rebuilt eligibility windows, are the context contract.
- Adventure-only prep output is not full session prep because it does not include the full campaign truth bundle.

Consequences:
- Draft generation reads from a provider view rendered from persisted packet content only. It does not perform current DB retrieval or rebuild equivalent context.
- Provider confirmations disclose that GM-private packet content, potentially including eligible raw adventure text, may be sent to the selected provider.
- Generation status is stored separately from usable draft artifacts, so failed runs do not look like "no draft".
- Every draft block cites packet item IDs and is validated against item content class, bucket, and warning metadata.
- Draft blocks are draft-only: they are not prep notes, canon, memory, progress, planning, public-safe text, or provider context for other tasks.

## DR-068: Saved Adventure Prep Is GM-Owned Prep, Not Truth

Decision: LLM-6B-2 saves selected exact adventure prep draft block versions as immutable GM-private `saved_prep_blocks`.

Rationale:
- Model-originated draft text becomes operational prep only after an explicit GM save action.
- Saved prep must be a snapshot, not a status flip on a mutable draft block.

Consequences:
- Saves require draft block ID, edit version, and canonical content hash. Version or hash mismatch rejects the save.
- Saved prep stores provenance back to the draft block, packet, packet items, and Adventure Source.
- Saved prep is GM-private operational material. It is not a Note, not campaign truth, not played evidence, not memory input, and not player-safe output.
- Stale or discarded lineage is rejected at save time. Later lineage changes appear as warnings; destructive source delete purges derived saved prep.
- Archive hides saved prep from active lists but is not privacy deletion.

## DR-069: Merged Prep Context Preserves Lanes; Merge Is Not Reconciliation

Decision: LLM-6B-3 persists GM-private merged prep context packet previews from selected saved adventure prep plus explicitly selected or narrowly scoped campaign lanes.

Rationale:
- Campaign-aware prep needs table truth, recaps, transcript projections, GM notes, planning intent, and saved adventure prep, but those lanes have different authority.
- Combining lanes must not resolve conflicts or flatten operational prep into campaign truth.

Consequences:
- Merged packet input is explicit and source-scoped. Accepted memory is explicit-only in v1; recap, transcript, note, and planning defaults are narrow and capped.
- Packet buckets preserve lane and authority labels such as campaign truth, reviewed summary, played evidence, GM-private note, planning intent, and adventure operational prep.
- Conflict diagnostics are unresolved warnings only. Shared refs without an explicit tension predicate become review diagnostics, not conflicts.
- Full packet detail is GM-private and persisted so future consumers use exact merged packet IDs.
- Redaction/staleness rules prevent notes and other sensitive lane bodies from becoming accidental shadow copies.

## DR-070: Session Prep Drafts Consume Exact Merged Packets

Decision: LLM-6B-4 generates campaign-aware GM-private session prep draft blocks from one exact non-stale merged prep context packet.

Rationale:
- Session prep is the first provider path that can see campaign truth lanes and adventure prep together, so backend validation must preserve authority labels instead of trusting prose.
- The model may draft from labeled lanes, but it may not retrieve new context, resolve conflicts, or convert planning/prep into truth.

Consequences:
- Provider views are rendered from persisted merged packet content only and use their own schema, policy, payload hash, and prompt hash.
- Provider confirmation is keyed by provider payload hash plus provider profile/locality/task family, so consent is not reused for changed provider views.
- Draft blocks cite merged packet item IDs. Backend derives canonical authority labels and authority notes from citations.
- Reviewed recaps use recap reminder roles; canon reminders are limited to accepted memory and played evidence.
- Conflict/review warning blocks use structured warning fields and backend-rendered markdown, with no proposed resolution fields.
- Drafts remain draft-only: no save, Notes, player-safe output, memory/canon/progress/planning mutation, or conflict resolution occurs in this slice.

## DR-071: Saved Session Prep Is Operational Prep, Not Notes Or Evidence

Decision: LLM-6B-5 saves selected exact session prep draft block versions as immutable GM-private `saved_session_prep_blocks`.

Rationale:
- Campaign-aware session prep contains mixed lane provenance, so saved output must preserve authority labels and warnings instead of being promoted into Notes or truth.
- GM save records what the GM chose to prepare; it does not change the campaign.

Consequences:
- Saves require draft block ID, edit version, and canonical content hash. Re-saving an active same-version row is idempotent; archived same-version rows cannot be restored by re-save.
- A partial unique active constraint ensures one active saved session prep snapshot per draft block.
- Saved session prep stores provenance to the draft, generation run, merged packet, cited merged packet items, authority labels, warnings, and source refs.
- Saved session prep is absent from Notes APIs, recall, memory candidates, canon APIs, provider context, public/player APIs, and generic debug/history.
- Draft edits after save mark lineage as changed but do not mutate the saved snapshot. Redaction or invalid provenance makes lineage unusable or purges content through the shared redaction path.

## DR-072: LLM Roadmap Decisions Are Documentation-Gated

Decision: Future LLM implementation slices must be selected from the implementation spec and Decision Register, or first be documented as a new candidate/decision before implementation.

Rationale:
- The LLM-6B chain evolved faster than the umbrella roadmap, which made it easy to plan from conversational memory rather than committed product boundaries.
- Prep, recall, Notes, player-safe, planning, canon, and provider paths have different authority and privacy consequences, so informal "what is next" selection is not safe enough.

Consequences:
- Before implementing a new LLM slice, docs must name the input artifact, output artifact, authority boundary, prohibited consumers, purge/redaction behavior, and acceptance tests.
- Candidate ideas such as run sheets, player-safe prep derivatives, planning-marker apply actions, divergence/adaptation, and object draft workflows remain candidates until documented as committed slices.
- A conversation may propose a candidate, but committed docs define the implementation contract.
