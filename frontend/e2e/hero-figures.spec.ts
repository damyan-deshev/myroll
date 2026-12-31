import { test, expect } from "@playwright/test";
import { WORKSPACE_SELECTION_KEY } from "../src/workspaceSelection";
const api = process.env.MYROLL_E2E_API_BASE ?? "http://127.0.0.1:8000";
test.use({
  launchOptions: {
    executablePath: process.env.CHROMIUM_PATH,
    args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
  }
});
test("a hero can start in a mapless case, be placed as a sculpture and come home", async ({
  page,
  context,
  request
}, info) => {
  test.setTimeout(80000);
  const errors: string[] = [];
  context.on("weberror", (e) => errors.push(e.error().message));
  context.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });

  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Фигурки " + Date.now() } })
  ).json();
  const base = api + "/api/campaigns/" + campaign.id;
  await page.addInitScript(
    ({ key, selection }) => {
      if (!sessionStorage.getItem(key)) sessionStorage.setItem(key, JSON.stringify(selection));
    },
    {
      key: WORKSPACE_SELECTION_KEY,
      selection: { campaignId: campaign.id, sceneId: null, sessionId: null }
    }
  );
  const modal = page.locator("dialog.pc-dialog");
  await page.route("**/api/llm/options", (r) =>
    r.fulfill({ json: { choices: [{ id: "openai_api", available: true, default_model_id: "fixture" }] } })
  );
  await page.route("**/api/llm/provider-profiles", (r) => r.fulfill({ json: { profiles: [] } }));
  await page.route("**/character-sheets/preview", (r) =>
    r.fulfill({
      json: {
        sheet: { name: "Mira Fern", appearance: "Превръзка на окото", dark: 90 },
        figure: {
          frame: "regular",
          head: "rabbit",
          hat: "none",
          hair: "bare",
          coat: "jacket",
          hand: "sword",
          detail: "patch",
          back: "none",
          cloth: "#570d2c",
          accent: "#d5af49",
          hair_color: "#d9c79e",
          timber: "#d9c79e"
        }
      }
    })
  );
  await page.goto("/gm/actors");
  await page.getByRole("button", { name: "Импортирай лист" }).click();
  await expect(modal.getByLabel("Изработи фигурка за кутийката")).toBeChecked();
  await modal.getByLabel("Текст от листа").fill("Mira Fern, darkvision 90 ft");
  await modal.getByRole("button", { name: "Разчети листа" }).click();
  await expect(modal.locator(".hero-turntable")).toHaveAttribute("data-ready", "true");
  expect(await (await request.get(base + "/figure-case")).json()).toEqual([]);
  await modal.getByText("Промени силуета").click();
  await modal.getByLabel("В ръката").selectOption("lute");
  await modal.getByRole("button", { name: "Създай героя" }).click();
  await expect(modal).toHaveCount(0);
  const items = await (await request.get(base + "/figure-case")).json();
  expect(items).toHaveLength(1);
  expect(items[0]).toMatchObject({
    scene_map_id: null,
    miniature: "hero",
    carving: { head: "rabbit", hand: "lute" }
  });
  await page.getByRole("button", { name: "Лист на героя" }).click();
  await modal.getByRole("button", { name: "Импортирай версия" }).click();
  await expect(modal.getByLabel("Предложи нов облик на фигурката")).not.toBeChecked();
  await modal.getByRole("button", { name: "Към листа" }).click();
  await modal.getByRole("button", { name: "Нов облик по описание и портрет" }).click();
  await expect(modal.getByLabel("Описание на героя")).toHaveValue(/Превръзка/);
  await modal.getByRole("button", { name: "Изработи фигурка" }).click();
  await modal.getByText("Промени силуета").click();
  await expect(modal.getByLabel("В ръката")).toHaveValue("sword");
  await modal.getByRole("button", { name: "Отмени импорта" }).click();
  await expect(modal.getByLabel("В ръката")).toHaveValue("lute");
  await modal.getByRole("button", { name: "Отказ", exact: true }).click();
  const res = await request.post(base + "/bundled-maps", {
    data: { pack_id: "witchlight-journey-v1", asset_id: "witchlight.way" }
  });
  expect(res.ok()).toBe(true);
  const map = (await res.json()).map;
  const scene = await (await request.post(base + "/scenes", { data: { title: "Поляна" } })).json();
  const link = await (
    await request.post(base + "/scenes/" + scene.id + "/maps", { data: { map_id: map.id, is_active: true } })
  ).json();
  const target = api + "/api/scene-maps/" + link.id;
  expect((await request.patch(target, { data: { view_3d: true } })).ok()).toBe(true);
  await page.evaluate(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: campaign.id, sceneId: scene.id, sessionId: null }
  });
  await page.goto("/gm/map");
  const gm = page.locator(".living-gm"),
    canvas = gm.getByLabel("3D карта", { exact: true });
  await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  const spot = gm.getByLabel("Място в картата");
  await spot.selectOption("spot-Q1");
  const tray = gm.locator(".case-button");
  await expect(tray).toContainText("1");
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await tray.click();
  const tile = gm.locator(".case-shelf [data-figure]").filter({ hasText: "Mira Fern" });
  await expect(tile.locator(".hero-icon")).toHaveAttribute("data-ready", "true");
  const id = await tile.getAttribute("data-figure");
  await gm.screenshot({ path: info.outputPath("case.png") });
  await tile.hover();
  await page.mouse.down();
  const bb = (await canvas.boundingBox())!;
  await page.mouse.move(bb.x + bb.width * 0.5, bb.y + bb.height * 0.49, { steps: 10 });
  const drop = page.waitForResponse(
    (r) => r.url().endsWith("/figure-case") && r.request().method() === "POST",
    { timeout: 6000 }
  );
  await page.mouse.up();
  const outcome = await drop;
  expect(outcome.ok(), await outcome.text()).toBe(true);
  const placed = (await outcome.json()).board.tokens.find((t: { id: string }) => t.id === id);
  expect(placed.carving.head).toBe("rabbit");
  await expect(gm.locator('[data-piece="hero"]')).toContainText("Mira Fern");
  await expect(tray).toContainText("0");
  const publish = page.waitForResponse((r) => r.url().endsWith("/player-display/show-map"));
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  const shared = (await (await publish).json()).payload;
  const mine = shared.tokens.find((t: { id: string }) => t.id === id);
  expect(mine.carving).toEqual(placed.carving);
  expect(mine.name).toBeNull();
  expect(mine.entity_id).toBeNull();
  expect(JSON.stringify(shared)).not.toContain("Mira Fern");
  const player = await context.newPage();
  await player.goto("/player");
  await expect(player.locator(".living-player")).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  await page.bringToFront();
  const rails = page.locator(".flow-play-rail");
  await rails.getByLabel("Място в картата").selectOption("spot-Q1");
  const sharedCanvas = player.getByLabel("3D карта", { exact: true });
  await expect(sharedCanvas).toHaveAttribute("data-section", "spot-Q1");
  await player.bringToFront();
  const pb = (await sharedCanvas.boundingBox())!;
  const zoom = async (p: typeof player, b: typeof pb) => {
    const x = b.x + b.width * 0.5,
      y = b.y + b.height * 0.5;
    await p.mouse.move(x, y);
    for (let i = 0; i < 4; i++) await p.mouse.wheel(0, -120);
    await p.mouse.move(x - b.width * 0.18, y);
    await p.mouse.down();
    await p.mouse.move(x - b.width * 0.15, y - b.height * 0.08, { steps: 10 });
    await p.mouse.up();
    await p.keyboard.down("Shift");
    await p.mouse.move(x, y);
    await p.mouse.down();
    await p.mouse.move(x - b.width * 0.043, y + b.height * 0.19, { steps: 10 });
    await p.mouse.up();
    await p.keyboard.up("Shift");
    await p.mouse.move(0, 0);
  };
  await zoom(player, pb);
  await player.screenshot({ path: info.outputPath("player.png") });
  expect((await request.patch(target, { data: { view_3d: false } })).ok()).toBe(true);
  expect(
    (await request.post(api + "/api/player-display/show-map", { data: { scene_map_id: link.id } })).ok()
  ).toBe(true);
  await expect(player.locator('[data-token-id="' + id + '"] .hero-icon')).toHaveAttribute(
    "data-ready",
    "true",
    { timeout: 15000 }
  );
  await player.screenshot({ path: info.outputPath("player-2d.png") });
  expect((await request.patch(target, { data: { view_3d: true } })).ok()).toBe(true);
  await page.bringToFront();
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await zoom(page, (await canvas.boundingBox())!);
  await gm.screenshot({ path: info.outputPath("table.png") });
  await page.reload();
  await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  await expect(gm.locator('[data-piece="hero"] .hero-icon')).toHaveAttribute("data-ready", "true");
  await gm.locator(".case-button").click();
  const pack = page.waitForResponse(
    (r) => r.url().endsWith("/figure-case") && r.request().method() === "POST",
    { timeout: 6000 }
  );
  await gm.locator('.case-shelf [data-figure="' + id + '"]').click();
  const returned = (await (await pack).json()).stored;
  expect(returned).toHaveLength(1);
  expect(returned[0]).toMatchObject({ id, carving: placed.carving, entity_id: placed.entity_id });
  expect(errors).toEqual([]);
});
