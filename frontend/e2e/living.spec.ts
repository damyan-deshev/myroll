import { expect, test, type Page } from "@playwright/test";
import { WORKSPACE_SELECTION_KEY } from "../src/workspaceSelection";
import board from "../../bundled/terrain/obsidian-v1/board.json" with { type: "json" };
const { cells, positions } = board;

const api = process.env.MYROLL_E2E_API_BASE ?? "http://127.0.0.1:8000";
test.use({
  launchOptions: {
    executablePath: process.env.CHROMIUM_PATH,
    args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
  },
  reducedMotion: "no-preference"
});

async function nextFrames(p: Page, n = 3) {
  await p.evaluate(
    (count) =>
      new Promise<void>((resolve) => {
        const step = () => (--count ? requestAnimationFrame(step) : resolve());
        requestAnimationFrame(step);
      }),
    n
  );
}

test("view the same living map from opposite sides, move to the gallery, reload and mask", async ({
  page,
  context,
  request
}, info) => {
  test.setTimeout(110_000);
  const errors: string[] = [];
  const watch = (p: Page) => {
    p.on("pageerror", (error) => errors.push(error.message));
    p.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
  };
  watch(page);
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Terrain " + Date.now() } })
  ).json();
  const link = api + "/api/campaigns/" + campaign.id;
  const session = await (await request.post(link + "/sessions", { data: { title: "Crossing" } })).json();
  const scene = await (
    await request.post(link + "/scenes", { data: { title: "Bridge", session_id: session.id } })
  ).json();
  await page.addInitScript(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: campaign.id, sessionId: session.id, sceneId: scene.id }
  });
  await page.goto("/gm/map");
  await page.getByLabel("Сцена", { exact: true }).filter({ visible: true }).waitFor();
  await page.getByRole("button", { name: "Добави карта", exact: true }).click();
  await page.locator(".living-feature").click({ timeout: 45000 });
  const gm = page.locator(".living-gm");
  await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  await gm.getByRole("button", { name: "Добави 4 видими фигури" }).click();
  const mage = gm.locator('[data-piece="azure"]');
  await expect(mage).toContainText("Двор · M9");
  await expect(gm.locator('[data-piece="red"]')).toContainText("Мост · M9");
  const published = page.waitForResponse((r) => r.url().endsWith("/player-display/show-map"));
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  const display = await (await published).json();
  expect(display.payload.terrain).toBe("obsidian-v1");
  const player = await context.newPage();
  watch(player);
  await player.goto("/player");
  const publicBoard = player.locator(".living-player");
  await expect(publicBoard).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  await expect(publicBoard.locator(".living-roster")).toHaveCount(0);
  await nextFrames(player);
  await player.screenshot({ path: info.outputPath("court.png") });
  await publicBoard.getByRole("button", { name: "Завърти на 180°" }).click();
  await player.mouse.move(0, 0);
  await expect(publicBoard.locator("canvas")).toHaveAttribute("data-bearing", "198");
  await player.screenshot({ path: info.outputPath("reverse.png") });
  await page.bringToFront();
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await nextFrames(page);
  await page.screenshot({ path: info.outputPath("gm.png") });
  const canvas = gm.locator("canvas");
  await expect(canvas).toHaveAttribute("data-bearing", "18");
  const box = (await canvas.boundingBox())!;
  const point = (cell: (typeof cells)[number], up = 0): [number, number] => {
    const { x, y, z } = cell,
      w = box.width,
      h = box.height,
      a = 0.306,
      t = 0.222;
    const depth =
      24.9 - (Math.sin(a) * x - (y - 0.83) * Math.cos(a)) * Math.cos(t) - (z + up - 2.77) * Math.sin(t);
    const k = (h * 24.9) / (2 * Math.max((11.84 * h) / w, 8.24) * depth);
    return [
      box.x + w / 2 + k * (x * Math.cos(a) + (y - 0.83) * Math.sin(a)),
      box.y +
        h / 2 +
        k * ((x * Math.sin(a) - (y - 0.83) * Math.cos(a)) * Math.sin(t) - (z + up - 2.77) * Math.cos(t))
    ];
  };
  const gallery = cells.find((c) => c.on === "gallery" && c.x === 0.5 && c.y === 6.5)!;
  await page.mouse.move(...point(cells[positions.azure], 0.58));
  await page.mouse.down();
  await page.mouse.move(...point(gallery), { steps: 5 });
  await expect(gm.locator(".living-hint")).toContainText("Галерия");
  const shot = await canvas.screenshot();
  await nextFrames(page, 7);
  expect(shot.equals(await canvas.screenshot())).toBeFalsy();
  const moved = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
  await page.mouse.up();
  const response = await (await moved).json();
  expect(response.route).toEqual([]);
  expect(response.player_display.payload).not.toHaveProperty("motion");
  await expect(mage).toContainText("Галерия");
  await expect(publicBoard.locator("canvas")).toHaveAttribute("data-bearing", "198");
  await page.reload();
  await expect(mage).toContainText("Галерия", { timeout: 20000 });
  await gm.getByRole("button", { name: "Отгоре" }).click();
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  const b = (await canvas.boundingBox())!,
    scale = Math.min(b.width / 25.4, b.height / 19.5);
  const chest = (await gm.locator('[data-piece="chest"]').boundingBox())!;
  await page.mouse.move(chest.x + 12, chest.y + 10);
  await page.mouse.down();
  await page.mouse.move(b.x + b.width / 2 - 1.5 * scale, b.y + b.height / 2 - 0.5 * scale, { steps: 5 });
  await expect(gm.locator(".living-hint")).toContainText("Мост");
  await page.keyboard.press("Tab");
  await expect(gm.locator(".living-hint")).toContainText("Двор");
  await page.mouse.up();
  await expect(gm.locator('[data-piece="chest"]')).toContainText("Двор · K9");
  await gm.getByRole("button", { name: "Върни последния ход" }).click();
  await expect(gm.locator('[data-piece="chest"]')).toContainText("Двор · P13");
  await page.getByRole("button", { name: "2D карта", exact: true }).click();
  await expect(gm).toHaveCount(0);
  await expect(publicBoard).toBeVisible();
  await page.getByText("Мъгла и разкриване", { exact: true }).click();
  await page.getByRole("button", { name: "Започни със скрита карта" }).click();
  await expect(publicBoard.locator("canvas")).toHaveAttribute("data-fog", "1", { timeout: 10000 });
  await expect(publicBoard.locator("canvas")).toHaveAttribute("data-bearing", "198");
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  await expect(player.locator(".render-player .map-canvas")).toHaveAttribute("data-fog", "1", { timeout: 10000 });
  await expect(publicBoard).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("flat art keeps its own dimensions and tokens on a rotatable tabletop", async ({
  page,
  request
}, info) => {
  test.setTimeout(80000);
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Table " + Date.now() } })
  ).json();
  const link = api + "/api/campaigns/" + campaign.id;
  const session = await (await request.post(link + "/sessions", { data: { title: "Village" } })).json();
  const scene = await (
    await request.post(link + "/scenes", { data: { title: "Tavern", session_id: session.id } })
  ).json();
  // Every production map now has a layout. Exercise the flat table with an upload.
  await page.setViewportSize({ width: 1024, height: 768 });
  const image = await page.screenshot({ type: "png" });
  const upload = await request.post(link + "/assets/upload", {
    multipart: {
      kind: "map_image",
      visibility: "public_displayable",
      name: "Village",
      file: { name: "map.png", mimeType: "image/png", buffer: image }
    }
  });
  expect(upload.ok()).toBe(true);
  const map = await (
    await request.post(link + "/maps", {
      data: { asset_id: (await upload.json()).id, name: "Village" }
    })
  ).json();
  expect(map.terrain).toBe("table-v1");
  await page.setViewportSize({ width: 1440, height: 900 });
  const assigned = await (
    await request.post(link + "/scenes/" + scene.id + "/maps", { data: { map_id: map.id, is_active: true } })
  ).json();
  const url = api + "/api/scene-maps/" + assigned.id;
  await request.post(url + "/tokens", {
    data: { name: "Sage", x: map.width / 2, y: map.height / 2, visibility: "player_visible" }
  });
  await page.addInitScript(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: campaign.id, sessionId: session.id, sceneId: scene.id }
  });
  await page.goto("/gm/map");
  await expect(page.locator(".render-gm")).toBeVisible();
  await page.getByRole("button", { name: "3D маса", exact: true }).click();
  const gm = page.locator(".living-gm"),
    canvas = gm.locator("canvas");
  await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 20000 });
  await page.getByText("Жетони", { exact: true }).first().click();
  await page.getByLabel("Фигура в 3D").selectOption("wolf");
  const saved = page.waitForResponse(
    (r) => r.request().method() === "PATCH" && r.url().includes("/api/tokens/")
  );
  await page.getByRole("button", { name: "Запази жетона", exact: true }).click();
  const savedModel = await (await saved).json();
  expect(savedModel.token.miniature).toBe("wolf");
  await expect(gm.locator('[data-piece="wolf"]')).toBeEnabled();
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await nextFrames(page);
  await page.screenshot({ path: info.outputPath("table.png") });
  await gm.getByRole("button", { name: "Отгоре" }).click();
  const b = (await canvas.boundingBox())!,
    scale = (Math.min(b.width / 25.4, b.height / 19.5) * 22) / Math.max(map.width, map.height * 1.3);
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.mouse.down();
  await page.mouse.move(
    b.x + b.width / 2 + map.width * scale * 0.25,
    b.y + b.height / 2 - map.height * scale * 0.25,
    { steps: 5 }
  );
  await expect(gm.locator(".living-hint")).toBeVisible();
  const moved = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
  await page.mouse.up();
  const token = (await (await moved).json()).board.tokens[0];
  expect(Math.abs(token.x - map.width * 0.75)).toBeLessThan(2 / scale);
  expect(Math.abs(token.y - map.height * 0.25)).toBeLessThan(2 / scale);
  const grid = await request.patch(api + "/api/maps/" + map.id + "/grid", {
    data: { grid_enabled: true, grid_size_px: 80, grid_offset_x: 12, grid_offset_y: -5 }
  });
  expect(grid.ok()).toBe(true);
  await page.reload();
  await expect(gm).toHaveAttribute("data-ready", "true");
  await gm.getByRole("button", { name: "Отгоре" }).click();
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  const table = (await canvas.boundingBox())!;
  const pawn = gm.locator('[data-piece="wolf"]');
  await pawn.hover();
  await page.mouse.down();
  await page.mouse.move(table.x + table.width / 2, table.y + table.height / 2, { steps: 4 });
  const snapped = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
  await page.mouse.up();
  expect((await (await snapped).json()).board.tokens[0]).toMatchObject({ x: 532, y: 355 });
  // Undo must also work for the original off-grid position.
  await gm.getByRole("button", { name: "Върни последния ход" }).click();
  await expect(gm.getByRole("button", { name: "Върни последния ход" })).toHaveCount(0);
  await gm.getByRole("button", { name: "Завърти на 180°" }).click();
  await expect(canvas).toHaveAttribute("data-bearing", "180");
  await page.getByRole("button", { name: "2D карта", exact: true }).click();
  await expect(page.locator(".render-gm")).toBeVisible();
  const current = await (await request.get(url + "/tokens")).json();
  expect(current.tokens[0].x).toBe(token.x);
  expect(current.tokens[0].y).toBe(token.y);
});

for (const [levels, kind, title] of [
  [2, "rise-merchant-v1", "Къщата на търговеца"],
  [3, "rise-nebula-v1", "Виолетовата мъглявина"],
  [2, "rise-twofires-v1", "Между два огъня"],
  [3, "rise-hoard-v1", "Хазната на удавниците"],
  [4, "rise-cave-complex-003-v1", "Люпилнята на царицата"],
  [5, "rise-cave-complex-031-v1", "Кулата на вдовицата"],
  [6, "rise-arena-lair-006-v1", "Тронът на първия дракон"]
] as const) {
  test(
    "preview and cross " + levels + " playable levels on " + kind,
    async ({ page, context, request }, info) => {
      test.setTimeout(kind === "rise-nebula-v1" ? 360000 : 165000);
      const errors: string[] = [];
      const writes: string[] = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("console", (m) => {
        if (m.type() === "error" || /too many active WebGL contexts/i.test(m.text())) errors.push(m.text());
      });
      page.on("request", (r) => {
        if (r.method() !== "GET" && r.url().includes("/api/")) writes.push(r.url());
      });
      const campaign = await (
        await request.post(api + "/api/campaigns", { data: { name: "Atlas " + Date.now() } })
      ).json();
      const link = api + "/api/campaigns/" + campaign.id;
      const session = await (await request.post(link + "/sessions", { data: { title: "Ladders" } })).json();
      const scene = await (
        await request.post(link + "/scenes", { data: { title: "Tower", session_id: session.id } })
      ).json();
      await page.addInitScript(
        ({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)),
        {
          key: WORKSPACE_SELECTION_KEY,
          selection: { campaignId: campaign.id, sessionId: session.id, sceneId: scene.id }
        }
      );
      const data = await (await request.get(api + "/api/terrain/" + kind)).json();
      await page.goto("/gm/map?levels=" + levels);
      const picker = page.locator(".atlas");
      await expect(picker.locator(".atlas-card")).toHaveCount(
        ({ 2: 224, 3: 260, 4: 93, 5: 24, 6: 7 } as const)[levels],
        { timeout: 45000 }
      );
      const card = picker.locator(".atlas-card").filter({ hasText: title });
      await card.scrollIntoViewIfNeeded();
      await expect
        .poll(() => card.locator("img").evaluate((el: HTMLImageElement) => el.naturalWidth))
        .toBe(640);
      await page.screenshot({ path: info.outputPath("atlas.png") });
      await card.click();
      const preview = page.getByRole("dialog", { name: "Преглед на карта" });
      await expect(preview.locator(".living-board")).toHaveAttribute("data-ready", "true", {
        timeout: 20000
      });
      // Cycle beyond Chromium's WebGL context limit and back to the same entry.
      // A stale renderer would otherwise evict another live canvas on this page.
      if (kind === "rise-nebula-v1") {
        const titles = await picker.locator(".atlas-card strong").allTextContents();
        const start = titles.findIndex((text) => text.trim() === title);
        for (let i = 1; i <= titles.length; i++) {
          await preview.getByRole("button", { name: "Следваща карта" }).click();
          await expect(preview.locator("header strong")).toHaveText(
            titles[(start + i) % titles.length].trim()
          );
          await expect(preview.locator(".living-board")).toHaveAttribute("data-ready", "true", {
            timeout: 20000
          });
        }
      }
      await preview.getByRole("button", { name: "2D оригинал" }).click();
      await expect(preview.locator(".atlas-stage img")).toBeVisible();
      await preview.getByRole("button", { name: "Следваща карта" }).click();
      await expect(preview).not.toContainText(title);
      await page.keyboard.press("ArrowLeft");
      await expect(preview).toContainText(title);
      await preview.getByRole("button", { name: "3D изглед" }).click();
      await expect(preview.locator(".living-board")).toHaveAttribute("data-ready", "true", {
        timeout: 20000
      });
      await page.screenshot({ path: info.outputPath("preview.png") });
      expect(writes).toEqual([]);
      await preview.getByRole("button", { name: "Използвай картата" }).click();
      const board = page.locator(".living-gm"),
        canvas = board.locator("canvas");
      await expect(board).toHaveAttribute("data-ready", "true", { timeout: 20000 });
      await board.getByRole("button", { name: "Добави 4 видими фигури" }).click();
      const actor = board.locator('[data-piece="wolf"]');
      await expect(actor).toContainText("Терен");
      const published = page.waitForResponse((r) => r.url().endsWith("/player-display/show-map"));
      await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
      expect((await (await published).json()).payload.terrain).toBe(kind);
      const player = await context.newPage();
      await player.goto("/player");
      const publicBoard = player.locator(".living-player");
      await expect(publicBoard).toHaveAttribute("data-ready", "true", { timeout: 20000 });
      await publicBoard.getByRole("button", { name: "Завърти на 180°" }).click();
      await expect(publicBoard.locator("canvas")).toHaveAttribute(
        "data-bearing",
        String((data.angle + 180) % 360)
      );
      await page.bringToFront();
      await board.evaluate((el) => el.scrollIntoView({ block: "center" }));
      await board.getByRole("button", { name: "Отгоре" }).click();
      await nextFrames(page);
      const b = (await canvas.boundingBox())!;
      const scale =
        Math.min(b.width / 25.4, b.height / 19.5) / Math.max(data.grid.cols / 24, data.grid.rows / 18);
      type Cell = { x: number; y: number; on: string };
      const cells: Cell[] = data.cells;
      const deck = "deck" + (levels - 1);
      const target = cells.findIndex(
        (c, i) =>
          c.on === deck &&
          !Object.values(data.positions).includes(i) &&
          Math.abs(c.y) < data.grid.rows * 0.31 &&
          cells.some((b) => b.x === c.x && b.y === c.y && b.on !== deck)
      );
      expect(target).toBeGreaterThan(-1);
      const from = (await actor.boundingBox())!;
      await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
      await page.mouse.down();
      await page.mouse.move(
        b.x + b.width / 2 + cells[target].x * scale,
        b.y + b.height / 2 - cells[target].y * scale,
        { steps: 5 }
      );
      const hint = board.locator(".living-hint");
      await expect(hint).toContainText(data.labels[deck]);
      await page.keyboard.press("Tab");
      await expect(hint).not.toContainText(data.labels[deck]);
      await page.keyboard.press("Shift+Tab");
      await expect(hint).toContainText(data.labels[deck]);
      const shot = await canvas.screenshot();
      await nextFrames(page, 7);
      expect(shot.equals(await canvas.screenshot())).toBeFalsy();
      const moved = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
      await page.mouse.up();
      const response = await (await moved).json();
      expect(response.route).toEqual([]);
      expect(response.player_display.payload).not.toHaveProperty("motion");
      expect(response.player_display.payload.tokens).toContainEqual(
        expect.objectContaining({ miniature: "wolf", surface: deck })
      );
      await expect(actor).toContainText(data.labels[deck]);
      await page.reload();
      await expect(actor).toContainText(data.labels[deck], { timeout: 20000 });
      await expect(picker).toHaveCount(0);
      expect(errors).toEqual([]);
    }
  );
}

test("filter the expansion and look up related maps in the whole catalog", async ({ page }) => {
  test.setTimeout(80000);
  await page.goto("/gm/map?levels=new");
  const picker = page.locator(".atlas");
  const cards = picker.locator(".atlas-card");
  await expect(cards).toHaveCount(457, { timeout: 45000 });
  await expect(picker.locator(".atlas-group")).toHaveCount(10);
  await picker.getByLabel("Брой нива").selectOption("3");
  await expect(cards).toHaveCount(184);
  await picker.getByLabel("Атмосфера").selectOption("Огън и буря");
  await expect(cards).toHaveCount(10);
  await picker.getByRole("button", { name: "Подземия 128" }).click();
  await expect(cards).toHaveCount(128);
  await picker.getByRole("button", { name: "Босове 69" }).click();
  await expect(cards).toHaveCount(69);
  await picker.getByLabel("Брой нива").selectOption("6");
  await expect(cards).toHaveCount(7);
  await expect(cards.locator("small").first()).toHaveText("Бос · 6 нива");
  await picker.getByRole("button", { name: "Всички 608" }).click();
  await expect(cards).toHaveCount(608);
  const loaded = page.waitForResponse((r) => r.url().endsWith("/search"));
  await picker.getByLabel("Търси по описание или име").fill("Тюркоазената бездна");
  const result = await (await loaded).json();
  await expect(cards.first().locator("strong")).toHaveText("Тюркоазената бездна");
  if (result.available) expect(new Set(result.ids).size).toBe(608);
  await cards.first().click();
  const dialog = page.getByRole("dialog", { name: "Преглед на карта" });
  const similar = page.waitForResponse((r) => r.url().endsWith("/search"));
  await dialog.getByRole("button", { name: "Подобни" }).click();
  const related = await (await similar).json();
  if (related.available) expect(new Set(related.ids).size).toBe(607);
  await expect(cards.first()).toBeVisible();
  await expect(cards.filter({ hasText: "Тюркоазената бездна" })).toHaveCount(0);
  await picker.getByLabel("Изчисти сходството").click();
  await expect(cards).toHaveCount(608);
  await expect(cards.filter({ has: page.locator("small", { hasText: "2D" }) })).toHaveCount(0);
  await cards.first().click();
  await dialog.getByRole("button", { name: "2D оригинал" }).click();
  await expect(dialog.getByRole("button", { name: "Използвай картата · 2D" })).toBeVisible();
  await expect(dialog.locator(".atlas-stage img")).toBeVisible();
});

test("select the 2D original from a six-level preview and reopen the same board in 3D", async ({
  page,
  request
}) => {
  test.setTimeout(80000);
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Original " + Date.now() } })
  ).json();
  const link = api + "/api/campaigns/" + campaign.id;
  const session = await (await request.post(link + "/sessions", { data: { title: "Long night" } })).json();
  const scene = await (
    await request.post(link + "/scenes", { data: { title: "Summit", session_id: session.id } })
  ).json();
  await page.addInitScript(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: campaign.id, sessionId: session.id, sceneId: scene.id }
  });
  const original = "myroll.battle_map.fantasy.core.large-sites.arena_lair.006";
  const path = "/gm/map?levels=6&pack=myroll_battle_maps_production_v1&asset=" + original;
  await page.setViewportSize({ width: 393, height: 848 });
  await page.goto(path);
  const dialog = page.getByRole("dialog", { name: "Преглед на карта" });
  await expect(dialog.locator(".living-board")).toHaveAttribute("data-ready", "true", { timeout: 20000 });
  const bar = (await dialog.getByRole("toolbar").boundingBox())!;
  const canvas = (await dialog.locator("canvas").boundingBox())!;
  expect(bar.y + bar.height).toBeLessThanOrEqual(canvas.y);
  expect(canvas.x + canvas.width).toBeLessThanOrEqual(393);
  await dialog.getByRole("button", { name: "2D оригинал" }).click();
  await dialog.getByRole("button", { name: "Използвай картата · 2D" }).click();
  await expect(page.locator(".render-gm")).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole("button", { name: "3D · 6 нива", exact: true }).click();
  await expect(page.locator(".living-gm")).toHaveAttribute("data-ready", "true", { timeout: 20000 });
  await page.goto(path);
  await dialog.getByRole("button", { name: "2D оригинал" }).click();
  await dialog.getByRole("button", { name: "Използвай картата · 2D" }).click();
  await expect(page.locator(".render-gm")).toBeVisible();
  await expect(dialog).toHaveCount(0);
  await page.reload();
  await expect(page.locator(".render-gm")).toBeVisible();
  const boards = await (await request.get(link + "/scenes/" + scene.id + "/maps")).json();
  expect(boards).toHaveLength(1);
  expect(boards[0].view_3d).toBe(false);
  expect(boards[0].map.terrain).toBe("rise-arena-lair-006-v1");
});

test("relief keeps the waterfall moving while a piece climbs the bank", async ({
  page,
  request,
  context
}, info) => {
  test.setTimeout(110000);
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (m) => {
    if (m.type() === "error" || /geometry buffers too small/i.test(m.text())) errors.push(m.text());
  });
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Rapids " + Date.now() } })
  ).json();
  const link = api + "/api/campaigns/" + campaign.id;
  const session = await (await request.post(link + "/sessions", { data: { title: "Outdoors" } })).json();
  const scene = await (
    await request.post(link + "/scenes", { data: { title: "Rapids", session_id: session.id } })
  ).json();
  await page.addInitScript(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: campaign.id, sessionId: session.id, sceneId: scene.id }
  });
  const kind = "relief-waterfall-cliff-crossing-001-v1";
  const data = await (await request.get(api + "/api/terrain/" + kind)).json();
  await page.setViewportSize({ width: 393, height: 848 });
  await page.goto("/gm/map?levels=falls&asset=" + data.map);
  const dialog = page.getByRole("dialog", { name: "Преглед на карта" });
  const demo = dialog.locator(".living-board");
  await expect(demo).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  await expect(page.locator(".atlas-card")).toHaveCount(19);
  await expect(dialog.getByRole("button", { name: "Релеф", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true"
  );
  expect(await dialog.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThan(2);
  await page.screenshot({ path: info.outputPath("falls-mobile.png") });
  await dialog.getByRole("button", { name: /^3D ·/ }).click();
  await expect(demo).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await dialog.getByRole("button", { name: "2D оригинал" }).click();
  await expect(dialog.locator(".atlas-stage img")).toBeVisible();
  await dialog.getByRole("button", { name: "Релеф", exact: true }).click();
  await expect(demo).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await page.setViewportSize({ width: 1440, height: 960 });
  await dialog.getByRole("button", { name: "Използвай картата · Релеф" }).click();
  const gm = page.locator(".living-gm"),
    canvas = gm.locator("canvas");
  await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 20000 });
  await gm.getByRole("button", { name: "Добави 4 видими фигури" }).click();
  const wolf = gm.locator('[data-piece="wolf"]');
  await expect(wolf).toContainText("Терен");
  const publication = page.waitForResponse((r) => r.url().endsWith("/player-display/show-map"));
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  expect((await (await publication).json()).payload.terrain).toBe(kind);
  const player = await context.newPage();
  await player.goto("/player");
  const audience = player.locator(".living-player");
  await expect(audience).toHaveAttribute("data-ready", "true", { timeout: 20000 });
  const bearing = Number(await audience.locator("canvas").getAttribute("data-bearing"));
  await audience.getByRole("button", { name: "Завърти на 180°" }).click();
  await expect(audience.locator("canvas")).toHaveAttribute("data-bearing", String((bearing + 180) % 360));
  await page.bringToFront();
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await gm.getByRole("button", { name: "Отгоре" }).click();
  await nextFrames(page);
  const b = (await canvas.boundingBox())!;
  const scale =
    Math.min(b.width / 25.4, b.height / 19.5) / Math.max(data.grid.cols / 24, data.grid.rows / 18);
  const target = data.cells.findIndex(
    (c: { on: string; z: number }, i: number) =>
      c.on === "relief-ledge" && c.z === 2 && !Object.values(data.positions).includes(i)
  );
  expect(target).toBeGreaterThan(-1);
  const actor = (await wolf.boundingBox())!;
  await page.mouse.move(actor.x + actor.width / 2, actor.y + actor.height / 2);
  await page.mouse.down();
  const drop = data.cells[target];
  await page.mouse.move(b.x + b.width / 2 + drop.x * scale, b.y + b.height / 2 - drop.y * scale, {
    steps: 5
  });
  const hint = gm.locator(".living-hint");
  await expect(hint).toContainText("Скала");
  await expect(hint).toContainText("+10 ft");
  const clip = {
    x: b.x + b.width / 2 - (data.grid.cols / 2 - 1.6) * scale,
    y: b.y + b.height / 2 - (data.grid.rows / 2 - 0.6) * scale,
    width: 1.55 * scale,
    height: 2.1 * scale
  };
  const before = await page.screenshot({ clip });
  await nextFrames(page, 9);
  expect(before.equals(await page.screenshot({ clip }))).toBeFalsy();
  const moved = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
  await page.mouse.up();
  const result = await (await moved).json();
  expect(result.route).toEqual([]);
  expect(result.player_display.payload).not.toHaveProperty("motion");
  expect(result.player_display.payload.tokens).toContainEqual(
    expect.objectContaining({ miniature: "wolf", surface: "relief-ledge" })
  );
  await expect(wolf).toContainText("Скала");
  const primary = page.locator(".map-primary-actions");
  await primary.getByRole("button", { name: "2D карта" }).click();
  await expect(page.locator(".render-gm")).toBeVisible();
  await primary.getByRole("button", { name: /^3D ·/ }).click();
  await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 20000 });
  await primary.getByRole("button", { name: "Релеф", exact: true }).click();
  await expect(wolf).toContainText("Скала");
  await page.reload();
  await expect(wolf).toContainText("Скала", { timeout: 20000 });
  const boards = await (await request.get(link + "/scenes/" + scene.id + "/maps")).json();
  expect(boards).toHaveLength(1);
  expect(boards[0].view_relief).toBe(true);
  await page.goto("/gm/map?levels=relief");
  await expect(page.locator(".atlas-card")).toHaveCount(99);
  expect(errors).toEqual([]);
});
