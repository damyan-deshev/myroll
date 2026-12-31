import { test, expect } from "@playwright/test";
import { WORKSPACE_SELECTION_KEY } from "../src/workspaceSelection";
import { readFileSync } from "node:fs";
const journey = JSON.parse(
  readFileSync(new URL("../../bundled/terrain/witchlight/index.json", import.meta.url), "utf8")
) as Record<string, { overview: boolean; places: [string, string, number, string][] }>;
const api = process.env.MYROLL_E2E_API_BASE ?? "http://127.0.0.1:8000";
test.use({
  launchOptions: {
    executablePath: process.env.CHROMIUM_PATH,
    args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
  },
  reducedMotion: "no-preference"
});
test("Carnival through the mirror and every board, with an independent audience", async ({
  page,
  request,
  context
}, info) => {
  test.setTimeout(240000);
  const errors: string[] = [];
  context.on("weberror", (e) => errors.push(e.error().message));
  context.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Witchlight " + Date.now() } })
  ).json();
  const scene = await (
    await request.post(api + "/api/campaigns/" + campaign.id + "/scenes", { data: { title: "Carnival" } })
  ).json();
  await page.addInitScript(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: campaign.id, sessionId: null, sceneId: scene.id }
  });
  await page.goto("/gm/map");
  await page.getByRole("button", { name: "Добави карта", exact: true }).click();
  await page.getByRole("button", { name: /^Карнавалът „Вещерска светлина“/ }).click({ timeout: 45000 });
  const gm = page.locator(".living-gm"),
    canvas = gm.locator("canvas"),
    spot = gm.getByLabel("Място в картата");
  const ready = async (key: string) => {
    await expect(canvas).toHaveAttribute("data-section", key, { timeout: 20000 });
    await expect(gm).toHaveAttribute("data-ready", "true");
  };
  await ready("spot-C1");
  const cast = page.getByRole("dialog", { name: "Персонажи от приключението" });
  const people = page.locator(".cast-open");
  const first = gm.locator('[data-piece="goblin"]').first();
  for (const [q, label] of [
    ["Midnight", "Билетчо"],
    ["Билетчо", "Чичо Тиктак"],
    ["Билетчо", "Никълас Полунощ"]
  ]) {
    await people.click();
    await cast.getByRole("searchbox").fill(q);
    await cast.locator(".cast-people button").first().click({ timeout: 5000 });
    await cast.getByLabel("Име в тази кампания").fill(label);
    await cast.getByText("Запази името", { exact: true }).click();
    await expect(first).toContainText(label);
    await cast.getByLabel("Затвори списъка").click();
  }

  await expect(gm.locator('[data-piece="snail"]')).toHaveCount(8);
  const publish = page.getByRole("button", { name: "Покажи на играчите", exact: true });
  await publish.click();
  const player = await context.newPage();
  await player.goto("/player");
  const screen = player.locator(".living-player canvas");
  await expect(screen).toHaveAttribute("data-section", "spot-C1", { timeout: 20000 });
  await expect(player.locator(".journey-page,.journey-route,.living-roster")).toHaveCount(0);
  await expect(player.getByText("Никълас Полунощ")).toHaveCount(0);
  const frame = page.locator(".flow-play-rail").getByLabel("Място в картата");
  await frame.selectOption("spot-C14");
  await expect(screen).toHaveAttribute("data-section", "spot-C14");
  await expect(canvas).toHaveAttribute("data-section", "spot-C1");
  await player.screenshot({ path: info.outputPath("race.jpg") });
  for (const [code] of journey.carnival.places) {
    await spot.selectOption("spot-" + code);
    await ready("spot-" + code);
  }
  await spot.selectOption("spot-C9");
  const next = gm.getByLabel("Карта от приключението");
  await expect(next).toHaveValue("way");
  const button = gm.locator(".journey-route button").last();
  const tray = gm.locator(".case-button");
  const doll = gm.locator('[data-piece="goblin"]').first();
  await doll.evaluate((el) => el.scrollIntoView({ block: "nearest", inline: "center" }));
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await doll.hover();
  await page.mouse.down();
  const box = (await tray.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 10 });
  await expect(tray).toHaveAttribute("data-hover", "true");
  const move = page.waitForResponse((r) => r.url().endsWith("/figure-case"));
  await page.mouse.up();
  expect((await move).ok()).toBe(true);
  await expect(gm.getByText("Никълас Полунощ", { exact: true })).toHaveCount(0);
  await button.click();
  await ready("spot-Q1");
  for (const [code] of journey.way.places) {
    await spot.selectOption("spot-" + code);
    await ready("spot-" + code);
  }
  await spot.selectOption("spot-Q1");
  await ready("spot-Q1");
  await tray.click();
  const tile = gm.locator(".case-shelf [data-figure]").filter({ hasText: "Никълас" });
  await expect(tile).toBeVisible();
  await gm.screenshot({ path: info.outputPath("case.jpg") });
  await tile.hover();
  await page.mouse.down();
  const bb = (await canvas.boundingBox())!;
  await page.mouse.move(bb.x + bb.width * 0.5, bb.y + bb.height * 0.49, { steps: 10 });
  const drop = page.waitForResponse(
    (r) => r.url().endsWith("/figure-case") && r.request().method() === "POST",
    { timeout: 5000 }
  );
  await page.mouse.up();
  expect((await drop).ok()).toBe(true);
  await expect(gm.locator('[data-piece="goblin"]')).toContainText("Никълас");
  await expect(screen).toHaveAttribute("data-section", "spot-C14");
  for (const [key, board] of Object.entries(journey)) {
    if (key === "way" || key === "carnival") continue;
    await next.selectOption(key);
    await button.click();
    await ready("spot-" + (board.overview ? "all" : board.places[0][0]));
    if (key === "farm") {
      await expect(gm.locator('[data-piece="elder"]')).toContainText("Мадрик Рослоф");
      await expect(gm.locator('[data-piece="mouse"]')).toHaveCount(2);
    }
    for (const [code] of board.places) {
      await spot.selectOption("spot-" + code);
      await ready("spot-" + code);
    }
    await spot.selectOption("spot-all");
    await ready("spot-all");
    await gm.screenshot({ path: info.outputPath(key + ".jpg") });
  }
  await next.selectOption("lake");
  const entry = gm.getByLabel("Вход на следващата карта");
  await entry.selectOption("D5");
  await button.click();
  await ready("D5");
  for (let i = 1; i <= 19; i++) {
    await gm.getByLabel("Локация в Даунфол").selectOption("D" + i);
    await ready("D" + i);
  }
  await next.selectOption("house");
  await entry.selectOption("B2");
  await button.click();
  await ready("B2");
  for (let i = 1; i <= 19; i++) {
    await gm.getByLabel("Колибата на Бавлорна", { exact: true }).selectOption("B" + i);
    await ready("B" + i);
  }
  await next.selectOption("carnival");
  await button.click();
  await ready("spot-C1");
  await expect(gm.locator('[data-piece="snail"]')).toHaveCount(8);
  await expect(gm.getByText("Никълас Полунощ", { exact: true })).toHaveCount(0);
  await expect(screen).toHaveAttribute("data-section", "spot-C14");
  await page.getByText("Мъгла и разкриване", { exact: true }).click();
  await page.getByRole("button", { name: "Започни със скрита карта" }).click();
  await expect(screen).toHaveAttribute("data-fog", "1", { timeout: 15000 });
  await page.getByRole("button", { name: "Разкрий всичко", exact: true }).click();
  await expect(screen).toHaveAttribute("data-fog", "2");
  await page.getByRole("button", { name: "2D карта", exact: true }).click();
  await publish.click();
  await expect(screen).toHaveCount(0);
  page.setDefaultTimeout(7500);
  const flat = page.locator(".case-flat");
  await flat.locator(".case-button").click();
  const onTable = flat.locator(".case-shelf [data-figure]").first();
  const pieceId = await onTable.getAttribute("data-figure");
  await onTable.click();
  await expect(flat.locator(".case-button")).toContainText("1");
  await flat.getByRole("button", { name: /В кутията/ }).click();
  await flat.locator('[data-figure="' + pieceId + '"]').click();
  const layer = page.locator(".token-placement-layer");
  await layer.click({ position: { x: 50, y: 45 } });
  await expect(flat.locator(".case-button")).toContainText("0");
  expect(errors).toEqual([]);
});

test("GM names and campaign stat blocks persist and an update leaves damage and initiative alone", async ({
  page,
  request
}, info) => {
  test.setTimeout(80000);
  page.setDefaultTimeout(11000);
  const post = async (path: string, data: object) => {
    const response = await request.post(api + "/api/" + path, { data });
    expect(response.ok()).toBe(true);
    return response.json();
  };
  const id = (await post("campaigns", { name: "Stat sheet " + Date.now() })).id;
  const root = "campaigns/" + id;
  const sessionId = (await post(root + "/sessions", { title: "Вечер" })).id;
  const sceneId = (await post(root + "/scenes", { title: "Панаир", session_id: sessionId })).id;
  const encounter = (
    await post(root + "/combat-encounters", { title: "Блатото", scene_id: sceneId, session_id: sessionId })
  ).id;
  const map = (
    await post(root + "/bundled-maps", { pack_id: "witchlight-journey-v1", asset_id: "witchlight.carnival" })
  ).map.id;
  await post(root + "/scenes/" + sceneId + "/maps", { map_id: map, is_active: true });
  await page.addInitScript(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: id, sessionId, sceneId }
  });
  await page.goto("/gm/map");
  const actor = "Bavlorna Blightstraw";
  await page.locator(".cast-open").click({ timeout: 35000 });
  const cast = page.locator(".witch-cast[open]");
  await cast.getByRole("searchbox").fill("Бавлорна Блайтстроу");
  await cast.locator(".cast-people button").first().click();
  await cast.locator(".sheet-open").click();
  const sheet = page.locator(".npc-sheet[open]");
  for (const [k, v] of Object.entries({
    cr: "16",
    hp: "322",
    ac: "21",
    wis: "24",
    spells: "Съновидение · воля 19",
    actions: "Мъгла"
  }))
    await sheet.locator("#stat-" + k).fill(v);
  await sheet.getByText("Запази данните").click();
  await expect(sheet.getByRole("status")).toHaveText("Запазено за кампанията");
  await sheet.screenshot({ path: info.outputPath("sheet.png") });
  await sheet.getByLabel("Затвори бойните данни").click();
  await cast.getByLabel("Име в тази кампания").fill("Леля Вили");
  await cast.getByText("Запази името", { exact: true }).click();
  await expect(cast.getByText("Леля Вили")).toBeVisible();
  await page.goto("/gm/combat");
  await page.getByRole("button", { name: "Добави участник" }).click();
  await page.getByLabel("Персонаж от приключението").selectOption(actor);
  await page.locator(".combat-sheet .sheet-open").click();
  await expect(sheet.locator("#stat-spells")).toHaveValue("Съновидение · воля 19");
  await sheet.getByText("Приложи в боя").click();
  await expect(page.getByLabel("Combatant name")).toHaveValue("Леля Вили");
  await expect(page.getByLabel("Combatant HP current")).toHaveValue("322");
  await page.getByLabel("Combatant HP current").fill("204");
  await page.getByLabel("Combatant initiative").fill("18");
  const saved = page.waitForResponse(
    (r) => r.url().endsWith("/" + encounter + "/combatants") && r.request().method() === "POST"
  );
  await page.getByRole("button", { name: "Добави в битката" }).click();
  const record = (await (await saved).json()).combatants[0];
  expect(record).toMatchObject({
    cast_key: actor,
    armor_class: 21,
    hp_current: 204,
    hp_max: 322,
    initiative: 18
  });
  await page.locator(".combat-sheet .sheet-open").click();
  await sheet.getByText("Нова версия").click();
  await sheet.getByLabel("Име на версията").fill("Зимата");
  await sheet.getByText("Създай", { exact: true }).click();
  const version = sheet.getByLabel("Бойна версия");
  await expect(version.locator("option:checked")).toHaveText("Зимата");
  await sheet.locator("#stat-hp").fill("389");
  await sheet.getByText("Запази данните").click();
  await expect(sheet.getByRole("status")).toHaveText("Запазено за кампанията");
  await version.selectOption("campaign");
  await expect(sheet.locator("#stat-hp")).toHaveValue("322");
  await version.selectOption({ label: "Зимата" });
  await expect(sheet.locator("#stat-hp")).toHaveValue("389");
  await sheet.getByText("Приложи в боя").click();
  await expect(page.getByLabel("Combatant HP current")).toHaveValue("204");
  await expect(page.getByLabel("Combatant HP max")).toHaveValue("389");
  await expect(page.getByLabel("Combatant initiative")).toHaveValue("18");
  const savedAgain = page.waitForResponse(
    (r) => r.url().endsWith("/combatants/" + record.id) && r.request().method() === "PATCH"
  );
  await page.getByRole("button", { name: "Запази участника" }).click();
  expect((await (await savedAgain).json()).combatants[0]).toMatchObject({
    hp_current: 204,
    hp_max: 389,
    initiative: 18
  });
  await page.screenshot({ path: info.outputPath("encounter.jpg") });
});
