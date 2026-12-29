import { expect, test, type Page } from "@playwright/test";
import { WORKSPACE_SELECTION_KEY } from "../src/workspaceSelection";
import board from "../../bundled/terrain/obsidian-v1/board.json" with { type: "json" };
const { cells, rope, positions } = board;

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
  await expect(gm.locator(".living-hint")).toContainText("По въжето");
  const shot = await canvas.screenshot();
  await nextFrames(page, 7);
  expect(shot.equals(await canvas.screenshot())).toBeFalsy();
  const moved = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
  await page.mouse.up();
  const response = await (await moved).json();
  expect(response.route).toEqual(expect.arrayContaining(rope));
  await expect(mage).toContainText("Галерия");
  await expect(canvas).toHaveAttribute("aria-busy", "true");
  await expect(publicBoard.locator("canvas")).toHaveAttribute("aria-busy", "true");
  expect(response.player_display.payload.motion.path).toEqual(response.route);
  await expect(canvas).toHaveAttribute("aria-busy", "false", { timeout: 8000 });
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
  await expect(player.locator(".render-player .map-canvas")).toBeVisible({ timeout: 10000 });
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
  const pack = (await (await request.get(api + "/api/bundled-asset-packs")).json())[0];
  const maps = await (await request.get(api + "/api/bundled-asset-packs/" + pack.id + "/maps")).json();
  const selected = maps.find((m: { terrain: string }) => m.terrain === "table-v1");
  const { map } = await (
    await request.post(link + "/bundled-maps", { data: { pack_id: pack.id, asset_id: selected.id } })
  ).json();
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
  await gm.getByRole("button", { name: "Завърти на 180°" }).click();
  await expect(canvas).toHaveAttribute("data-bearing", "180");
  await page.getByRole("button", { name: "2D карта", exact: true }).click();
  await expect(page.locator(".render-gm")).toBeVisible();
  const current = await (await request.get(url + "/tokens")).json();
  expect(current.tokens[0].x).toBe(token.x);
  expect(current.tokens[0].y).toBe(token.y);
});
