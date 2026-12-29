# Playing a 3D map

Open **Игра → Карта** at [the GM table](http://127.0.0.1:5173/gm/map). The [player display](http://127.0.0.1:5173/player) has an independent camera.

1. Choose **Добави карта** or **Смени карта** and open **Обсидиановият двор · 3D**. This links the authored terrain to the current scene. Existing map links keep their saved view.
2. On an empty court, **Добави 4 видими фигури** creates four player-visible campaign tokens. For individual pieces, use **Жетони → Фигура в 3D** and save the token. A portrait or colored pawn works too. On any other map choose **3D маса** to use the original art as a playing surface with the same miniatures.
3. Choose **Покажи на играчите** when the scene is ready. The 2D and 3D view buttons change the GM's saved choice. Publish again to change the audience's view. Once a map is live, edits to visible tokens appear on the player display.
4. Drag a figure by its model or from the strip along the bottom. Dots show reachable cells in the court. At an overlap, use Tab, Shift+Tab, the wheel or a sustained touch to cycle between possible destinations. Escape cancels. Undo submits the previous landing for validation against the current board.

The guard and mage start at M9 on different levels. Try dragging the mage to the gallery. The mage and guard can take the rope. A wolf or chest takes the stairs and needs a clear route across the bridge. A token over an unsupported part of the original image stays in the GM strip for explicit placement.

| Camera control | Action |
| --- | --- |
| Drag empty space | Orbit the board |
| 180° | Move to the opposite side at the same elevation |
| Wheel or − / + | Zoom |
| Shift + drag, right drag or drag in the overhead view | Pan |
| Кино / Маса / Отгоре | Cinematic perspective, orthographic table or overhead view |
| Camera icon in Кино | Toggle gentle camera drift while idle |
| Expand icon | Enter or leave fullscreen |

Solid geometry occludes the pieces. Changing the camera never moves a piece. The environment keeps moving during a drag and while a piece follows its route. Reduced motion starts the atmosphere paused.

## State and visibility

The scene map stores the view choice. A token retains its source-image pixel coordinates, miniature and supporting surface. Moving on the original 2D image places the token back on the ground. Renaming it or resizing it preserves its level. The court uses one playable cell per figure. The flat table accepts positions in the original image's coordinate system.

The server checks the board version, occupancy and route in one SQLite transaction. Player views get the published tokens and the accepted path of a visible move. Loading an existing projection starts at the saved destination. Camera state, tentative paths and GM-only figures stay local to the GM. With an active fog mask the audience sees the masked 2D source. WebGL initialization failures also fall back to the existing map renderer.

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
  cp artifacts/terrain-preview/*.glb.gz frontend/public/terrain/obsidian-v1/
```

A changed layout needs a new terrain version and a review of saved supports. The bundled board is shared by the server and client. The application supplies the versioned meshes and texture kit, while the campaign archive stores the source art and scene state. The court-specific lighting, magma, cloth, rope and character motion live in `frontend/src/map/living/`. The two compressed GLBs separate the four reusable miniatures from the terrain.

Use a separate local test database for `frontend/e2e/living.spec.ts`. It creates campaigns and publishes test maps.
