# Myroll Documentation

Updated: 2026-11-14

Start here:

- [Наръчник за кампанията](CAMPAIGN-FIELD-GUIDE.md) — **Подготовка · Игра · Материали**, ръчно приключване, публичен preview, незадължителна AI помощ и архиви. Включва и запазените инструкции за подробните Advanced инструменти и възстановяване след проблем.

Ежедневният път е: **Нова кампания** създава и първа сесия → запиши план в **Подготовка** → **Започни игра** → добави карта и записвай случилото се → **Приключи сесия** с ръчно резюме, въпроси и място за продължаване. Изборът на карта я свързва с текущата сцена, а при липса на сцена създава такава към сесията. При приключване се запомня избраната сцена. Публичният preview показва какво виждат играчите; показването, скриването и паузата са изрични действия.

В **Материали** са изображения, лични бележки, персонажи и приключения. **⋯ → AI настройки** е незадължително: запазената AI чернова се чете цялата при повторно отваряне и не попълва автоматично ръчния дневник или canon. **Advanced interface** е изключен по подразбиране, пази се за браузъра и отваря подробните редактори. **⋯ → Данни и архив** остава достъпно без Advanced.

AI достъпът се избира между **OpenAI API** със сървърния `OPENAI_API_KEY`, **Codex абонаментна квота** със самостоятелен Myroll вход през OpenAI и **OpenAI-съвместим endpoint**. Default е моделът `gpt-6.1-sol`; точният модел може да се промени преди избора за сесията. След успешна проверка доставчикът и моделът се закрепват за тази сесия. Няма зависимост от Hermes и няма автоматичен преход от изчерпана Codex квота към платен API. Подробните стъпки са в наръчника.

**Параметри на модела** показва възможностите и техния източник за текущия доставчик/модел. Reasoning започва на **medium** само при описана поддръжка; sampling и лимитът на отговора остават непосочени, докато човекът не ги избере. Параметрите участват в проверката и закрепения избор за сесията. Непотвърдените ръчни описания са обозначени изрично.

1. `01-product-design.md`
   - Product thesis, user model, MVP scope, player-facing display semantics, core flows, and product risks.

2. `02-high-level-architecture.md`
   - Runtime surfaces, bounded contexts, storage strategy, inter-window communication, rendering architecture, testing strategy, and implementation slices.

3. `03-low-level-architecture.md`
   - TypeScript-style data models, display messages, map/fog/token models, storage schema, command registry, sanitizer rules, and milestone acceptance criteria.

4. `04-llm-product-and-implementation.md`
   - Product definition, lane model, context rules, provider harness, proposal lifecycle, memory inbox, API surface, task catalog, and implementation slices for Myroll Scribe.

Implementation planning:

- `ROADMAP.md`
- `BACKLOG.md`
- `DECISION-REGISTER.md`
- `SCRIBE-GM-FAQ.md`
  - GM-facing Scribe field guide for model-quality warnings, screenshots, and manual recovery paths that may later become contextual UI hints.
- `SECURITY-REVIEW-FOLLOWUP.md`
- `BATTLE-MAP-ASSET-HANDOFF.md`
  - Current curated battle-map production pack location, bundled asset-pack requirement, manifest contract, importer starting point, and gridless-map calibration requirements.

Current implementation pivot:

```text
SQLite:
  durable source of truth

FastAPI:
  local control plane

Filesystem:
  asset blob storage

Browser:
  UI/runtime/cache, not durable campaign storage
```

Backend startup:

```bash
scripts/start_backend.sh
```

The script creates/reuses `.venv`, installs requirements, backs up an existing non-empty SQLite DB, runs Alembic migrations, seeds demo data idempotently, and starts Uvicorn on `127.0.0.1:8000` by default.

Full dev stack:

```bash
scripts/start_dev.sh
```

The dev script starts the backend, waits for `/health`, installs frontend dependencies, and starts Vite on `127.0.0.1:5173` by default. Open `/gm` for the default three-part GM workflow and `/player` for the local public presentation surface.

GM surfaces:

```text
/gm           default preparation workflow
/gm/prep      Подготовка: session plan, scenes, contextual tools
/gm/play      Игра: current material, live notes, public preview
/gm/materials Материали: images, notes, actors, adventures

Advanced interface:
/gm/overview  detailed GM overview
/gm/map       focused map/fog/token workbench
/gm/library   assets, notes, and public snippets
/gm/actors    entities and party tracker
/gm/combat    encounters and initiative
/gm/adventure adventure processing tools
/gm/scene     scene orchestration and staged display
/gm/floating  advanced floating widget canvas
```

Demo profile:

```bash
scripts/reset_demo.sh
scripts/start_demo.sh
```

The demo uses isolated data under `data/demo` by default, disables the normal dev seed, and imports the original public `Chronicle of the Lantern Vale` fixture plus generated original demo assets. Local display-name overrides can be placed in ignored `demo/local/name-map.private.json`; the committed `demo/local/name-map.example.json` is public-safe.

Export and restore:

```bash
# Create an Export from ⋯ → Данни и архив, or use the API.
scripts/restore_export.sh data/demo/exports/myroll.<timestamp>.export.tar.gz /tmp/myroll-restored-data
```

**Backup DB** contains only the database. **Export** produces a `.tar.gz` archive containing a SQLite snapshot, managed assets, and `myroll-export.json`. Both are available without Advanced. Restore is offline/script-only and targets a new data dir; there is no restore form in the UI.

Current implemented slices:

- local backend foundation;
- default **Подготовка · Игра · Материали** workflow, first-session creation, manual session journal/start/finish, remembered selected scene, contextual map picker, and browser-specific Advanced preference;
- campaign/session/scene writes and runtime activation;
- persistent GM cockpit workspace;
- local player display service;
- image asset import and public image display;
- scene-linked map display with public `/player` map projection;
- durable manual fog over scene maps with active-only public fog mask serving;
- scene-map tokens with public/private visibility, label filtering, fog reveal rules, and active-only token portrait serving.
- private GM notes, explicit public snippet snapshots, safe markdown preview, and `/player` text display.
- system-agnostic entities, typed custom fields, explicit party roster, and sanitized `/player` party cards.
- manual combat encounters, initiative order, turn state, curated public statuses, and sanitized `/player` initiative projection.
- scene orchestration with private scene activation, linked context, staged public display, and explicit publish.
- local backup/export/restore, Storage / Demo widget, original public demo profile, ignored private local override map, and generated demo asset pack.
- laptop-friendly multi-surface GM shell with the original floating canvas preserved at `/gm/floating`.
- first Myroll Scribe spine plus branch/player-safe/canonization slices: live DM capture, correction events, provider harness, reviewed context preview, session recap draft/save, targetless Memory Inbox accept, aliases, basic recall, branch proposal cards, planning markers, proposal-marker canonization via accepted memory, player-safe recap drafting, public-safety warning gate, and LLM export redaction.

Frontend verification:

```bash
npm --prefix frontend test -- --run
npm --prefix frontend run build
PLAYWRIGHT_BASE_URL=http://127.0.0.1:5173 MYROLL_E2E_API_BASE=http://127.0.0.1:8000 npm --prefix frontend run test:e2e
```

Playwright screenshots are written to `artifacts/playwright/`, including GM cockpit, player display, image display, map display, fog reveal states, token visibility states, public snippet text reveal states, party card projection states, initiative projection states, and scene context staging/publish states.

The real provider Scribe recap journey is opt-in because it calls a local/LAN OpenAI-compatible model:

```bash
scripts/run_scribe_recap_real_llm_e2e.sh
```

By default the runner uses `http://192.168.1.117:1234/v1` with model `Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-Q8_K_P`. Override with `MYROLL_E2E_LLM_BASE_URL` and `MYROLL_E2E_LLM_MODEL` when needed.

The longer real provider Scribe campaign journey exercises the branch-to-recap loop and writes human-review reports under ignored `artifacts/e2e/scribe-campaign-real/`:

```bash
scripts/run_scribe_campaign_real_llm_journey.sh
```

That journey simulates staged DM captures, a correction event, branch proposal generation, option 2 selection, planning-marker adoption, a later played-event capture, session recap, memory accept, recall, and `/player` payload identity. It is meant to catch semantic drift as well as hard boundary failures. The current discipline checks verify that transcript chronology is rendered as first-class metadata, proposal bodies do not leak into future context, markers remain planning-only, speculative proposal language does not become direct evidence, accepted memory uses canonical `evidenceRefKind`/`evidenceRefId` citations, and linked memory candidates canonize marker/option state only when the model produced a valid reviewed marker link.

Core product invariant:

```text
GM Workspace:
  private, complete, operational

Player Display:
  public, curated, safe to project/share

Scene Runtime:
  connects notes, maps, entities, tools, and staged player-facing output
```

Scene activation is private by default. `/player` changes only after an explicit display command or staged scene display publish.

MVP threat model:

```text
/player is a non-adversarial presentation surface on the GM machine.
It prevents accidental reveal during projection/screen-share.
It is not a remote-player security boundary.
```

Browser infrastructure invariants:

- Browser storage is no longer the source of truth for campaign data. If used later for UI cache/runtime artifacts, persistence status should still be surfaced where relevant.
- Current fog MVP persists and republishes only committed operations. Future live fog reveal should send vector operations during drag; full raster snapshots are only for debounce/pointer-up resync.
- Display communication uses a layered transport: `postMessage` for opener-managed windows, `BroadcastChannel` for same-partition windows, and durable state for reconnect.
