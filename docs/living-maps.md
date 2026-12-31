# Playing a 3D map

For a prepared adventure, see [Downfall and the operating guide for building the next table](adventure-tables.md). In the map picker choose D4–D6 for the bridge or D1–D19 for the lake. Each board has its own positions and fog. On the lake choose **По простора** to follow the washing from the factory to the cottage, or **D4–D6** to isolate the bridge without changing boards. The controls under **Играчите виждат** steer the public camera independently of the main GM view.

Open **Игра → Карта** at [the GM table](http://127.0.0.1:5173/gm/map). The [player display](http://127.0.0.1:5173/player) has an independent camera.

1. Choose **Добави карта** or **Смени карта**. Under **Атлас на картите**, browse [224 two-level maps](http://127.0.0.1:5173/gm/map?levels=2), [260 three-level maps](http://127.0.0.1:5173/gm/map?levels=3) and [124 taller encounters](http://127.0.0.1:5173/gm/map?levels=tall). Each count includes the ground floor. Click a thumbnail to open an interactive preview with four sample figures. Compare **2D оригинал**, rotate the camera and use the arrow keys to browse. **Използвай картата** opens the current preview mode (2D, Релеф or 3D) in the scene. The three-level group includes **Обсидиановият двор**.
2. On an empty Релеф or multi-level map, **Добави 4 видими фигури** creates four player-visible campaign tokens. For individual pieces, use **Жетони → Фигура в 3D** and save the token. A portrait or colored pawn works too. On maps without a layout choose **3D маса** to use the original art as a playing surface with the same miniatures.
3. Choose **Покажи на играчите** when the scene is ready. The 2D and 3D view buttons change the GM's saved choice. Publish again to change the audience's view. Once a map is live, edits to visible tokens appear on the player display.
4. Drag a figure by its model or from the strip along the bottom. Dots show free cells on each level. Drop a piece to place it immediately at the selected centre. It keeps its facing and can be picked up again at once. At an overlap, use Tab, Shift+Tab, the wheel or a sustained touch to cycle between possible destinations. Escape cancels. Undo submits the previous landing for validation against the current board.

In the Obsidian Court the guard and mage start at M9 on different levels. Try dragging the mage to the gallery. Try the same move with the wolf while the chest blocks the bridge. The GM can put any piece on any free support regardless of the path between them. A token over an unsupported part of the original image stays in the GM strip for explicit placement.

| Camera control | Action |
| --- | --- |
| Drag empty space | Orbit the board |
| 180° | Move to the opposite side at the same elevation |
| Wheel or − / + | Zoom |
| Shift + drag (including three-finger drag on macOS), right drag or drag on empty space overhead | Pan in screen coordinates. Shift takes precedence over picking. |
| Кино / Маса / Отгоре | Cinematic perspective, orthographic table or overhead view |
| Camera icon in Кино | Toggle gentle camera drift while idle |
| Expand icon | Enter or leave fullscreen |

Solid geometry occludes the pieces. While the GM holds a miniature, its entire silhouette follows the pointer above the landing ring. Other screens retain the saved position until the drop succeeds. Changing the camera never moves a piece. The environment keeps moving throughout the drag and drop. Reduced motion starts the atmosphere paused.

### Two displays and GPU load

A living map animates on each visible display. With a stationary camera the main board and player display each target 30 frames per second. Moving a piece, turning, zooming, panning or drifting the camera raises that view to 60. The small public preview targets 15. Each display keeps its resolution, antialiasing and effects. The environment uses elapsed time, so moving a piece keeps the water and flames running at the same speed.

For a still image choose **Пауза на атмосферата** in the relevant view. Camera, fog and piece changes still redraw the board. Choose **Съживи сцената** to restart it. A tab hidden behind another tab or a board scrolled completely out of view stops drawing. Switching tabs on the GM display leaves the visible projector running. Fully covering the map with fog keeps only the mist moving on the public display.

To check the renderer on another device, use a test database and two visible browser windows. Record actual resolution and refresh rate, GPU load and energy for stationary views and Shift-drag, then cover each tab in turn. Compare the same camera and fog revision. Include an open lake, a close-up, a cottage floor, lava, a waterfall and a tall arena. The browser regression suite includes `frontend/e2e/living-work.spec.ts`, which counts WebGL passes while changing visibility, roofs and fog.

## Playing outdoors

Open [Релеф](http://127.0.0.1:5173/gm/map?levels=relief) and choose **Атмосфера** to browse 33 woodland paths, 13 glades, 17 gardens, 17 beaches and [19 waterfalls](http://127.0.0.1:5173/gm/map?levels=falls). The same artwork is available under **2D оригинал**, **Релеф** and the numbered **3D** view. **Всички** and **Нови** start on the outdoor version where available. A floor filter opens the multi-level version.

Try [Пътят на козирозите](http://127.0.0.1:5173/gm/map?levels=falls&asset=myroll.battle_map.fantasy.diverse.wilderness.waterfall_cliff_crossing.004). Select **Използвай картата · Релеф**, then **Добави 4 видими фигури**. Drag the mage to a lit point on the ledge near the waterfall. The hint shows the landing surface and height. Each playable square has a single surface. The falling water, plunge pool and high cliffs are scenery. Switch to **Отгоре** or rotate **180°** to see behind a rock.

The view choice belongs to the scene. The original pixel coordinates stay fixed as you change views. A piece without a support in the new view stays available in the GM strip under **За поставяне**. Drag it to a free square to place it. **Покажи на играчите** publishes the chosen view. Open **Отвори /player** on the shared display. A black screen is the default until you publish. Use **Мъгла и разкриване** to paint the overhead plan while the table stays in 3D. A published board follows mask edits immediately. Changing the GM view stays private until the next publication. Drag, Shift-drag or scroll within **Играчите виждат** to control the shared camera through BroadcastChannel in the same browser profile and origin. After **Скрий** or **Пауза**, select **Покажи картата** in that panel. The server recomputes visibility on resume. A stale tab asks you to reload positions if the scene changed during a move.

## Finding an encounter

[Нови](http://127.0.0.1:5173/gm/map?levels=new) contains the latest 457 layouts. Combine **Брой нива** and **Атмосфера** to narrow the selection. [Всички](http://127.0.0.1:5173/gm/map?levels=all) includes every map in the selected pack. The current pack contains 608 artworks across ten themes. **Подобни** in a preview uses that artwork as a reference. Switch to **Всички** to include the rest of the pack.

[Босове](http://127.0.0.1:5173/gm/map?levels=boss) lists 69 encounters. With the starter set, the red guard holds the summit and the chest is on the ascent. [Подземия](http://127.0.0.1:5173/gm/map?levels=crawl) lists 128 dungeons. Hanging lights mark their galleries. The two filters overlap. Encounter descriptions suggest actions for the GM to run at the table.

Choose [four](http://127.0.0.1:5173/gm/map?levels=4), [five](http://127.0.0.1:5173/gm/map?levels=5) or [six](http://127.0.0.1:5173/gm/map?levels=6) levels. In **Тронът на първия дракон**, send the wolf up one flank while the mage takes the other. The entrance has three flights. Every higher level has two. Rotate 180° to see behind a gallery. To pick an obscured miniature, drag it from the roster. To land beneath the summit, switch to **Отгоре**, hold the piece over the stack and cycle until the hint names the destination.

With local EmbeddingGemma 2 installed, try **дъждовна нощ над покривите**, **мост над лава** or **мрачно място за засада над вода**. The first query loads the model. **По сходство** shows up to 36 matches after filtering. The model compares the query with the original images, descriptions and available 3D previews. Exact title matches come first. For a broad query, narrow the theme, compare the 2D original and use **Подобни** from the closest scene. While a new index builds, **По име и описание** uses the local catalog text. The same text search works without model dependencies.

### After generating a new map pack

1. Publish a validated pack under `bundled/asset_packs/` or a directory in `MYROLL_BUNDLED_ASSET_PACKS_DIR`. The [pack format](BATTLE-MAP-ASSET-HANDOFF.md) includes artwork, descriptive titles, tags, category files and checksums. Publish the entire immutable version together. MyRoll detects a new or replaced manifest on the next catalog request.
2. With the local model installed, opening the catalog schedules an index check in the background. Each registered pack has a separate index. New categories use their supplied labels and tags. Optional Bulgarian groups and descriptions live in [themes.json](../bundled/terrain/atlas-v1/themes.json).
3. After publishing 3D thumbnails or as a final generation step, run the command below to finish indexing before play. The CLI and the server use the same validated registry and builder. Each image, text and scene preview is cached by content and model version. An updated complete index replaces the old file atomically. An incompatible snapshot is ignored.

```sh
source .venv/bin/activate
python -m pip install -c requirements.txt -r requirements-map-search.txt
# Place the local EmbeddingGemma 2 SentenceTransformers snapshot in
# $MYROLL_DATA_DIR/map-search/embeddinggemma-2 (default data/map-search/embeddinggemma-2).
python -m scripts.index_maps
python -m scripts.index_maps --pack myroll_battle_maps_production_v1 --html MyRoll-Atlas.html
```

The optional HTML file contains thumbnails, keyword search and 24 precomputed neighbours per map. Open a scene directly from a card. Use `--url` for a different MyRoll frontend. Set `MYROLL_MAP_SEARCH_DIR` to relocate the entire model, cache and index directory, `MYROLL_AUTO_INDEX=0` for CLI-only updates, or `MYROLL_EMBED_DEVICE=cpu` to override Apple GPU selection. Queries stay local. The catalog excludes campaign uploads and private player state.

### Mobile atlas

Build a read-only site from the production HTML export above. Use the project virtual environment, the frontend dependencies and the `cwebp` command. Start with a fresh output directory for each release.

```sh
source .venv/bin/activate
python -m scripts.atlas.mobile MyRoll-Atlas.html artifacts/mobile-atlas/dist
python -m http.server 18861 --bind 127.0.0.1 --directory artifacts/mobile-atlas/dist
```

Preview at [localhost](http://127.0.0.1:18861/). Deploy the contents of `dist` at the root of a private static site. The export includes the bundled artwork, WebGL viewer, terrain and search catalog. It runs independently of the GM server. Repeat the export and deploy after changing the maps or engine. For changes confined to the page in `scripts/atlas/mobile/`, add `--page-only` to the build command to reuse the generated assets.

Open `/?show=relief` or `/?show=falls` to start with a collection. Tap a card to compare its views, drag to rotate, or copy the browser address to return to the same map and view. Search matches words in the catalog. **Подобни** uses the precomputed neighbours. **Запазени** stores bookmarks in the current browser.

## State and visibility

The scene map stores the view choice. A token retains its source-image pixel coordinates, miniature and supporting surface. Moving on the original 2D image places the token back on the ground. Renaming it or resizing it preserves its level. On multi-level maps each figure occupies one playable cell. A figure underneath a bridge can share the same source coordinates with a figure on it. The flat table snaps drops to the centre of each visible grid cell, including cropped cells at the artwork edges. With the grid disabled it accepts free positions. Undo restores the original pixel position in both modes.

For maps with levels, the server checks the board version, support and occupancy in one SQLite transaction. The GM and player display apply the saved positions directly. Only visible tokens are published. Camera state, drop targets and GM-only figures stay local to the GM. In manual mode the same source pixel mask clips all levels in a column in 3D and covers the image and grid in 2D. The server filters whole miniatures by the centre of their base, including their labels and portraits. In manual mode explicitly public plain markers stay visible and WebGL initialization failures fall back to the masked 2D renderer.

### Automatic vision for any campaign

[Table instructions in Bulgarian](adventure-tables.md#кой-вижда-на-общия-екран). Store the scene's illumination, user-drawn walls, door states, effects, mode and explored masks on the scene-map link. Each campaign stores one vision profile per linked character, identified by entity ID or, for a recurring cast member, by cast key. This includes sharing, blindness, special senses and the carried effect. Renaming a character or replacing all its tokens preserves the profile. Unlinked pieces keep their own settings through the figure case. Reusing an image leaves exploration and door states independent. A stale editor cannot overwrite another scene's changes. A GET of the vision editor supplies an optimistic version. POST previews have no side effects. PUT applies settings to the last published projection if the scene is on screen. Resume and movement recompute it. The GM can drop a piece anywhere legal. The result uses the final supported cell.

### Player character sheets

[GM workflow](adventure-tables.md#листове-на-героите). Import a single PC through the campaign's character sheet preview. MyRoll renders PDF pages locally, including form fields, and sends the selected pages and text to the chosen model on the GM's command. A pinned session reuses its snapshot. A standalone read leaves the session unbound. The preview writes nothing to the campaign. Only an explicit create or versioned update stores the reviewed fields on the private entity record. Keep those fields outside general entity responses, player projections and scene AI prompts.

Resolve senses separately for each linked PC. A manual override wins, including zero range or a cleared blindness flag. Then use an explicit value on the reviewed sheet, a named custom field such as `darkvision_ft`, `devils_sight`, `true_sight` or `blindsight`, a combined `Senses` or `Сетива` custom field, then a labelled senses line in the character notes. Use feet internally and convert 1.5 metres to 5 feet. Missing ranges default to zero. Leave sharing and carried effects under GM control. Keep NPC stat blocks independent. A sheet edit refreshes the already published automatic view, preserving the active map, camera and display mode. Saving a different scene's vision can refresh shared PC overrides on the current view.

Regression coverage lives in `backend/tests/test_character_sheets.py` and `frontend/e2e/character-sheets.spec.ts`. Use a synthetic filled sheet for live provider checks. The browser test stubs model output and exercises the real sheet editor, token link, overrides, re-import and reload.

#### Personal miniatures

On first import the sheet reader asks the selected model for a miniature in the same request. A separate portrait goes last and takes precedence over older art on the pages. A figure-only read uses the GM's editable brief and selected portrait. Only appearance and a proposed design may come back from that read. Re-importing stats keeps the existing piece by default.

Keep the visual vocabulary in sync across `backend/app/character_figures.py`, `HeroFigure.tsx` and `hero.js`. Small wooden figures have unpainted faces, a cork base, a readable outline and a few dyed details. Build one mesh with the shared sculptor for the sheet, case, 2D portrait and 3D table. The preview renders on demand. The public projection accepts enumerated cuts and four colours, subject to the same visibility rules as the piece. Portrait inputs and sheet descriptions stay out of it.

The campaign case can hold an approved design before the first scene. A first successful drop creates a map token with the same ID in the placement transaction. Subsequent trips use the regular case. Preserve the PC link and any vision overrides. Recolouring or resculpting updates that one piece in place. A temporary alternative in the token picker keeps the personal design available.

Exercise the workflow with `backend/tests/test_character_figures.py`, `frontend/src/map/living/HeroFigure.test.ts` and `frontend/e2e/hero-figures.spec.ts`. For a live model check, include a different older picture among the pages, a current portrait and a written colour change. Check the original stats and both player views after placement.

### Measuring visibility

Use the terrain grid or the upload's configured size and offset. Distances are Euclidean in three dimensions between cell centres, eyes four feet above support. Intersect closed wall panels and solid platform faces, including grazing corners. The rectangular bounds in `surfaces` include solid tiles that cannot hold figures. Add those to the deck and its shading without adding a movement target. Sight and lighting are independent. Distinguish visibility of a lit target across an unlit interval from a cloud that intersects the ray. The optional scene horizon caps each observer in feet. Switching between 3D and its plan retains observers on all supports. An upper floor alone shows a neutral footprint over unseen ground. Manual concealment, GM hide, force reveal, observer vision and memory are evaluated in that order. Memory stores one bit of knowledge per surface and never stores actors. The display receives just the aggregate field and filtered tokens. In automatic mode this applies to plain markers too. A missing renderer fails closed. The map artwork remains a shared display asset.

#### Preparing walls

Run the following from the repository root with the Python environment active and frontend packages installed. Both the atlas and relief builders run this step automatically. Use it directly after changing a model, a procedural scene or its plan. The thumbnail publisher checks the result before rendering.

```sh
python -m scripts.atlas.sight
python -m scripts.atlas.sight --check
```

Commit `bundled/terrain/sight-v1.json` with the board and restart the backend. The check regenerates the catalog from all registered layouts, so it detects a changed model even when the underlying map image stays the same. Keep this catalog on the server. Public layouts omit private sight metadata.

- For models, the builder slices the stationary triangle mesh at eye height above the supports, collects cutaway walls and uses the same placement rules as the renderer for solid columns and scenery. Give a new atlas prop a solid core or put it in the transparent set in `scripts/atlas/sight.py`. Use the placement callback after clearance and scale are final. Keep mobile actors and particles separate.
- For paintings, the builder traces strokes once per source. Raised versions reuse the drawing and add their own geometry. Imported images run the same detector on the local server with the configured grid. High contrast plans can have light or dark backgrounds. Coverage on illustrations varies with shadows and furniture. Inspect key openings and sightlines with a character on each side.
- The GM can toggle the drawing layer, remove a generated obstruction or turn a contour into a door. These edits reference stable segment keys in the scene. The line overlay is a separate preview control. Hand-drawn walls remain independent.
- For a bespoke board, supply an explicit private `sight` object as the authoritative plan. It takes precedence over tracing. Supply `{"walls":[]}` for deliberately open ground. New procedural builders should expose their static geometry to `frontend/scripts/bake-sight.mjs` or produce this object alongside the visible plan. Keep campaign-specific data in map modules.

The shared solver uses these conventions.

- `walls` contains vertical segments with `x, y, end_x, end_y` in cells from the upper left, optional `base, top` in vertical grid units, and a stable `key` for each `kind: "door"`. Windows pass sight. User-drawn segments instead persist in original image pixels, with base and height in feet.
- `storeys` contains disjoint rectangles as `[left, top, right, bottom, id]` with exclusive upper bounds for unfolded plans. Each id isolates a floor. `floor_fill` can set `[column, row, height]` for structural cells that cannot hold figures. Bridges and galleries on a common board use distinct supports and elevation tests.
- `veils` optionally lists separate footprints by `surface` with `key`, GM `label` and approach `distance` in feet. The surface must have one support per column. A near observer below the surface sees its outline. An observer at that height can resolve occupants under the ordinary sight rules. A custom renderer may use the corresponding numeric signal in layout order. Camera position never unlocks the footprint.
- Decorative lamps have no rules effect until marked. Partial vision suppresses decorative local illumination and cast shadows on the player display to prevent giveaways.

For each new family test a fresh campaign, an upload with a shifted grid, a blocked doorway and two supports at the same XY. Check the GM preview and the actual player canvas in both views. The regression suites are `backend/tests/test_auto_sight.py`, `backend/tests/test_vision.py`, `frontend/src/map/sight.test.ts` and `frontend/e2e/vision.spec.ts`.

## Adding a map to the atlas

Each entry in [plans.json](../bundled/terrain/atlas-v1/plans.json), [expansion.json](../bundled/terrain/atlas-v1/expansion.json) or [collection.json](../bundled/terrain/atlas-v1/collection.json) links to an existing bundled image by its stable asset ID, SHA-256 and exact grid. The atlas order controls the picker. Each map supplies a Bulgarian title, a tactical description, an initial camera azimuth in degrees, a material palette, ground features and one to five elevated decks. The original artwork remains the ground texture. The browser builds the raised surfaces, supports, stairs, animated ornaments and local lighting from the shared layout.

The current collection is reproducible from [the encounter list](../scripts/atlas/encounters.csv) and [the offline builder](../scripts/atlas/build.py). Choose a stable map ID from the production manifest, the total level count, a footprint pattern, a boss flag, a title and an encounter prompt. The builder samples the original art per cell, places props, excludes hazards, and tries stair placements while checking the playable graph. A seed from each image checksum keeps unrelated maps stable. To rebuild with the project environment and NumPy installed, run the following from the repository root.

```sh
source .venv/bin/activate
python -m pip install -r requirements-atlas.txt
python -m scripts.atlas.build --check  # Compare with the saved layouts
python -m scripts.atlas.build          # Write the new collection
git diff -- bundled/terrain/atlas-v1/collection.json
```

The runtime reads the committed plans. Vite includes only titles, prompts and filter metadata in the picker. Restart the backend after updating the plans and check the new layouts in the preview before rendering the thumbnails. The batch option `--new` covers the current collection. For a single scene use `scripts/prepare_atlas.sh arena-lair-006`.

Use grid units from the top left of the original map. The scene uses positive X east and positive Y north, with height in Z. The graphics layer converts this to Three.js coordinates.

| Plan field | Meaning |
| --- | --- |
| `boss`, `crown` | Mark a boss fight, place the red guard at the top and select the summit ornament |
| `crawl` | Include the encounter in the dungeon filter and add hanging lights |
| `land` | Union of the playable footprints on the ground |
| `holes` | Areas removed from ground movement, including water, shafts and walls |
| `sites` | Props specified as a kind, centre X, centre Y and size. Each reserves space on the ground |
| `decks[].tiles` | Union of footprints for that storey |
| `decks[].stairs` | Each flight specifies the high landing tile X, Y, downhill direction N/E/S/W and width. Extra lanes extend east or south |

A footprint takes three numbers for a circle (X, Y, radius), four for a rectangle (left, top, exclusive right and bottom) or a longer sequence of polygon vertices. Each floor is 2.5 grid units above the previous one. Four intermediate treads connect each pair of landings. Any free tread can hold a piece. Keep the landings clear. The compiler reserves headroom below stairs and connects each tread only along its flight.

[The server compiler](../backend/app/atlas.py) generates the authoritative cell graph and four starting positions. The GM, gallery and player display obtain the same board from `GET /api/terrain/{kind}`. Keep the terrain ID stable for cosmetic changes. A topology change requires a new version and a plan for saved supports.

Run `python -m pytest -q backend/tests/test_atlas.py` from the repository root in the project virtual environment. Tests match the selection to the production pack, check clearance and reachability with starting figures in place, then exercise publication and movement on each grid size. With the local backend and Vite running, render the picker thumbnails from the actual application with Playwright.

```sh
cd frontend
node scripts/render-atlas.mjs
cp ../artifacts/atlas/rise-*-v1.jpg public/terrain/atlas-v1/
```

For a single render, publish and index step, run `scripts/prepare_atlas.sh --new` from the project root with the optional search dependencies installed. The renderer looks up each terrain in the registered packs. It copies only completed previews into the public directory before refreshing the indexes.

Use `--new` to render the expansion. Pass short names such as `nebula coliseum` to re-render individual entries. Use `PLAYWRIGHT_BASE_URL` to select another Vite port and `CHROMIUM_PATH` for a local Chromium executable.

## Preparing outdoor layouts

Run `python -m scripts.atlas.relief` after generating the main atlas. The planner uses the original artwork, category and grid to select ground, cluster climbable terrain and reserve scenery. Adjust the placement rules when adding an art family. The waterfall family currently has a river along the left edge. Keep its rendering and excluded cells aligned when moving the river. Use `--check` to verify the checked-in plans. The server compiles these plans separately from the multi-level boards. Restart the backend after a change, then run `scripts/prepare_atlas.sh --relief` to render and index their previews. Run `python -m pytest -q backend/tests/test_relief.py` to check placement, variant switches, publication, fog and the water data.

### Baking the waterfalls

The browser loads one compressed 48 × 48 × 48 liquid volume sequence on demand. Marching cubes reconstructs a moving surface between the 96 frames. The first 16 frames blend across the seam. The renderer varies the initial phase and rate for each map and animates the pool, spray, light and mist independently.

For a new bake, use Blender 5.3, the atlas Python environment and the [original waterfall project](https://github.com/sid-bhargav/Whitewater-Fluid-Simulation/blob/d08ed8c9646824f45f09d9ce4827b9f05cf6be05/waterfall.blend). See [credits](../frontend/public/terrain/water/CREDITS.md). Run from the repository root with a local copy of `waterfall.blend`. The uncompressed working cache for the three simulations occupies 5.7 GB.

```sh
source .venv/bin/activate
mkdir -p artifacts
work=$(mktemp -d "$PWD/artifacts/rapids-XXXXXXXX")
source_file=/path/to/waterfall.blend
for profile in rapid fork shelf
do
  blender -b --factory-startup --disable-autoexec -t 10 "$source_file" \
    --python-exit-code 1 -P scripts/atlas/bake_waterfall.py -- "$work/$profile" 176 112 "$profile" || exit 1
  python -m scripts.atlas.pack_waterfall "$work/$profile" "frontend/public/terrain/water/$profile.bin" || exit 1
done
```

Open [the falls](http://127.0.0.1:5173/gm/map?levels=falls) to check the lip and contact with the river from both sides. Refresh previews and the index after a visual change. The original project SHA-256 is `c7d6af6f6ffb97c83ebf90ed5c68537c7ed2cb9fc54e62d45cbccaba15b26fda`.

## Preparing the Obsidian Court

Blender is the authoring tool. The browser loads local [glTF assets](https://threejs.org/docs/pages/GLTFLoader.html) and draws the scene with [Three.js and WebGL 2](https://threejs.org/docs/pages/WebGLRenderer.html). The source image checksum and dimensions identify the authored variant. Ordinary images have a flat tabletop. Their artwork alone does not specify which crossings are bridges or where access to the upper floor begins.

For a new export from the tagged Blender master, run the following from the repository root with Blender 5.3. Replace the input path with the editable local project.

```sh
blender -b --factory-startup --disable-autoexec /path/to/LivingCourt.blend \
  --python-exit-code 1 -P scripts/prepare_terrain.py -- artifacts/terrain-preview
```

The exporter works in memory. It selects meshes tagged with `level` and `module`, reads the scene's `plan` JSON, uses the viewport material palette and tests the geometry for floor support, clearance and connectivity. Model origins are defined by the starting positions in the plan. Apply object transforms before export. The current planner supports rectangular surfaces, straight stair flights running north and one rope.

For a compatible visual update, compare the proposed board with the version in use before installing the new meshes.

```sh
cmp artifacts/terrain-preview/board.json bundled/terrain/obsidian-v1/board.json &&
  cp artifacts/terrain-preview/*.glb.gz frontend/public/terrain/obsidian-v1/ &&
  python -m scripts.atlas.sight
```

A changed layout needs a new terrain version and a review of saved supports. The bundled board is shared by the server and client. The application supplies the versioned meshes and texture kit, while the campaign archive stores the source art and scene state. The court-specific lighting, magma, cloth, rope and character motion live in `frontend/src/map/living/`. The two compressed GLBs separate the four reusable miniatures from the terrain.

Use a separate local test database for `frontend/e2e/living.spec.ts`. It creates campaigns and publishes test maps.
