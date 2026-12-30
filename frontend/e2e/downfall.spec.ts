import { expect, test, type Page, type APIRequestContext } from "@playwright/test";
import { WORKSPACE_SELECTION_KEY } from "../src/workspaceSelection";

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

async function warmPixels(player: Page) {
  const png = await player.screenshot();
  return player.evaluate(async (data) => {
    const img = new Image();
    img.src = "data:image/png;base64," + data;
    await img.decode();
    const w = img.width,
      h = img.height;
    const ctx = new OffscreenCanvas(w, h).getContext("2d")!;
    ctx.drawImage(img, 0, 0);
    // Count warm pixels on the two halves, excluding camera controls.
    const pixels = ctx.getImageData(0, Math.floor(h * 0.22), w, Math.floor(h * 0.56)).data;
    const counts = [0, 0];
    for (let i = 0; i < pixels.length; i += 4)
      if (pixels[i] > 80 && pixels[i] > pixels[i + 2] * 1.3) counts[(i / 4) % w < w / 2 ? 0 : 1]++;
    return counts;
  }, png.toString("base64"));
}

test("Downfall keeps one table across all three views and moves independent pawns", async ({
  page,
  context,
  request
}, info) => {
  test.setTimeout(110_000);
  const errors: string[] = [];
  const watch = (p: Page) => {
    p.on("pageerror", (error) => errors.push(error.message));
    p.on("console", (m) => {
      if (m.type() === "error") errors.push(m.location().url + " " + m.text());
    });
  };
  watch(page);
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Downfall " + Date.now() } })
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
  await page.getByRole("button", { name: /^Witchlight · Downfall · D4–D6/ }).click({ timeout: 45000 });
  const gm = page.locator(".living-gm");
  await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  const doll = gm.locator('[data-piece="clapperclaw"]');
  await expect(gm.locator("[data-piece]")).toHaveCount(33);
  await expect(doll).toContainText("Мост · R9");
  const groups = gm.getByLabel("Група фигурки");
  await groups.selectOption({ label: "D5 · Мост" });
  await expect(gm.locator("[data-piece]")).toHaveCount(11);
  const published = page.waitForResponse((r) => r.url().endsWith("/player-display/show-map"));
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  const display = await (await published).json();
  expect(display.payload.terrain).toBe("downfall-v1");
  const player = await context.newPage();
  watch(player);
  await player.goto("/player");
  const screen = player.locator(".living-player");
  await expect(screen).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  await expect(screen.locator(".living-roster")).toHaveCount(0);
  await nextFrames(player);
  await player.screenshot({ path: info.outputPath("Downfall.jpg") });
  const rail = page.locator(".flow-play-rail");
  const miniature = rail.locator(".flow-player-preview .living-player canvas");
  await expect(miniature).toHaveAttribute("data-bearing", "6");
  await miniature.scrollIntoViewIfNeeded();
  const windowBox = (await miniature.boundingBox())!;
  await page.mouse.move(windowBox.x + windowBox.width / 2, windowBox.y + windowBox.height / 2);
  await page.mouse.down();
  await page.mouse.move(windowBox.x + windowBox.width * 0.7, windowBox.y + windowBox.height * 0.6, {
    steps: 6
  });
  await page.mouse.up();
  await expect(miniature).not.toHaveAttribute("data-bearing", "6");
  const bearing = (await miniature.getAttribute("data-bearing"))!;
  await expect(screen.locator("canvas")).toHaveAttribute("data-bearing", bearing);
  await expect(gm.locator("canvas")).toHaveAttribute("data-bearing", "6");
  await rail.getByRole("button", { name: "Скрий", exact: true }).click();
  await expect(player.locator(".player-blackout")).toBeVisible();
  await rail.getByRole("button", { name: "Покажи картата", exact: true }).click();
  await expect(screen.locator("canvas")).toHaveAttribute("data-bearing", bearing, { timeout: 15000 });
  await expect(screen).toHaveAttribute("data-ready", "true");
  await screen.getByRole("button", { name: "Начален изглед" }).click();
  await expect(miniature).toHaveAttribute("data-bearing", "6");
  for (const name of ["D4", "D5", "D6"]) {
    await screen.getByRole("button", { name, exact: true }).click();
    await player.mouse.move(0, 0);
    await nextFrames(player);
    await player.screenshot({ path: info.outputPath(name + ".jpg") });
  }
  await screen.getByRole("button", { name: "Покриви" }).click();
  await screen.getByRole("button", { name: "Начален изглед" }).click();
  await nextFrames(player);
  await player.screenshot({ path: info.outputPath("closed.jpg") });
  await screen.getByRole("button", { name: "Покриви" }).click();
  await screen.getByRole("button", { name: "Завърти на 180°" }).click();
  await expect(screen.locator("canvas")).toHaveAttribute("data-bearing", "186");
  // Freeze only the audience atmosphere so a change in this crop means a change in placement.
  await screen.getByRole("button", { name: "Отгоре" }).click();
  await screen.getByRole("button", { name: "Пауза на атмосферата" }).click();
  await nextFrames(player);
  const viewport = (await screen.locator("canvas").boundingBox())!;
  const unit = Math.min(viewport.width / ((25.4 * 35) / 24), viewport.height / 20);
  const clip = {
    x: viewport.x + viewport.width / 2 - unit / 2,
    y: viewport.y + viewport.height / 2 + 2.5 * unit,
    width: unit,
    height: unit
  };
  const landing = () => player.screenshot({ clip });
  const empty = await landing();
  await gm.getByRole("button", { name: "Отгоре" }).click();
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await gm.screenshot({ path: info.outputPath("gm.jpg") });
  const canvas = gm.locator("canvas"),
    box = (await canvas.boundingBox())!;
  const px = Math.min(box.width / ((25.4 * 35) / 24), box.height / 20);
  const point = (x: number, z: number): [number, number] => [
    box.x + box.width / 2 + x * px,
    box.y + box.height / 2 + z * px
  ];
  // Shift takes priority even when a macOS drag starts on the miniature.
  await page.mouse.move(...point(0, 0));
  await page.keyboard.down("Shift");
  await page.mouse.down();
  await page.mouse.move(...point(4, 2), { steps: 4 });
  await expect(gm.locator(".living-hint")).toHaveCount(0);
  await page.mouse.up();
  await page.keyboard.up("Shift");
  await expect(canvas).toHaveAttribute("data-bearing", "0");
  await expect(doll).toContainText("Мост · R9");
  await page.mouse.down();
  await page.mouse.move(...point(4, 4));
  await expect(gm.locator(".living-hint")).toContainText("Езеро · R11");
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await gm.getByRole("button", { name: "Начален изглед" }).click();
  await nextFrames(page);
  await page.mouse.move(...point(0, 0));
  await page.mouse.down();
  await page.mouse.move(...point(0, 3), { steps: 6 });
  await expect(gm.locator(".living-hint")).toContainText("Езеро · R12");
  // The held model is above the green ring, even though no drop was sent.
  const [x, y] = point(0, 3);
  const clipHeld = { x: x - 5, y: y - 17, width: 10, height: 10 };
  const carried = await page.screenshot({ clip: clipHeld });
  const warm = await page.evaluate(async (data) => {
    const img = new Image();
    img.src = "data:image/png;base64," + data;
    await img.decode();
    const ctx = new OffscreenCanvas(10, 10).getContext("2d")!;
    ctx.drawImage(img, 0, 0);
    const pixels = ctx.getImageData(0, 0, 10, 10).data;
    let count = 0;
    for (let i = 0; i < pixels.length; i += 4) if (pixels[i] > pixels[i + 2] * 1.3) count++;
    return count;
  }, carried.toString("base64"));
  expect(warm).toBeGreaterThan(10);
  expect((await landing()).equals(empty)).toBe(true);
  await gm.screenshot({ path: info.outputPath("carrying.png") });
  const before = await canvas.screenshot();
  await nextFrames(page, 7);
  expect((await canvas.screenshot()).equals(before)).toBeFalsy();
  const dropped = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
  await page.mouse.up();
  const result = await (await dropped).json();
  expect(result.route).toEqual([]);
  expect(result.player_display.payload).not.toHaveProperty("motion");
  await expect(doll).toContainText("Езеро · R12");
  // The model must already be pickable at the destination, even on a long move.
  await page.mouse.down();
  await page.mouse.move(...point(1, 3));
  await expect(gm.locator(".living-hint")).toContainText("Езеро · S12");
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await expect.poll(async () => (await landing()).equals(empty)).toBe(false);
  const placed = await landing();
  await nextFrames(player, 6);
  expect((await landing()).equals(placed)).toBe(true);
  await gm.getByRole("button", { name: "Върни последния ход" }).click();
  await expect(doll).toContainText("Мост · R9");
  await expect.poll(async () => (await landing()).equals(empty)).toBe(true);
  await groups.selectOption({ label: "D6 · Двор" });
  await expect(gm.locator("[data-piece]")).toHaveCount(15);
  const croc = gm.locator('[data-piece="snoodle"]');
  await croc.evaluate((el) => el.scrollIntoView({ inline: "center", block: "nearest" }));
  await croc.hover();
  await page.mouse.down();
  await page.mouse.move(...point(-9, 0), { steps: 8 });
  await expect(gm.locator(".living-hint")).toContainText("Фабрика");
  await page.mouse.up();
  await expect(croc).toContainText("Фабрика");
  await page.reload();
  await expect(croc).toContainText("Фабрика", { timeout: 15000 });
  await expect(gm.locator("[data-piece]")).toHaveCount(33);
  await expect(doll).toContainText("Мост · R9");
  // Paint only the factory while staying in 3D. A 180° turn must carry the
  // reveal to the opposite side of the screen and keep the court hidden.
  await page.getByText("Мъгла и разкриване", { exact: true }).click();
  await page.getByRole("button", { name: "Започни със скрита карта" }).click();
  const projection = screen.locator("canvas");
  await expect(projection).toHaveAttribute("data-fog", "1", { timeout: 10000 });
  const plan = page.locator(".fog-editor .fog-interaction");
  await plan.evaluate((el) => el.scrollIntoView({ block: "center" }));
  const bounds = (await plan.boundingBox())!;
  const paint = page.waitForResponse((r) => r.url().endsWith("/fog/operations"));
  await page.mouse.move(bounds.x + bounds.width * 0.03, bounds.y + bounds.height * 0.12);
  await page.mouse.down();
  await page.mouse.move(bounds.x + bounds.width * 0.38, bounds.y + bounds.height * 0.9, { steps: 6 });
  await page.mouse.up();
  const edited = (await (await paint).json()).player_display.payload;
  expect(edited.terrain).toBe("downfall-v1");
  expect(edited.tokens.length).toBeGreaterThan(0);
  expect(edited.tokens.every((t: { x: number }) => t.x < 850)).toBe(true);
  await expect(projection).toHaveAttribute("data-fog", "2");
  await expect(gm).toBeVisible();
  const imageStats = () => warmPixels(player);
  const [left, right] = await imageStats();
  expect(left).toBeGreaterThan(500);
  expect(right).toBe(0);
  await screen.getByRole("button", { name: "Завърти на 180°" }).click();
  await expect(projection).toHaveAttribute("data-bearing", "180");
  const [turnedLeft, turnedRight] = await imageStats();
  expect(turnedLeft).toBe(0);
  expect(turnedRight).toBeGreaterThan(500);
  await page.getByRole("button", { name: "2D карта", exact: true }).click();
  await expect(gm).toHaveCount(0);
  await rail.getByRole("button", { name: "Скрий", exact: true }).click();
  await expect(player.locator(".player-blackout")).toBeVisible();
  await page.reload();
  await rail.getByRole("button", { name: "Покажи картата", exact: true }).click();
  await expect(projection).toHaveAttribute("data-fog", "2", { timeout: 15000 });
  await expect(projection).toHaveAttribute("data-bearing", "180");
  await page.getByText("Мъгла и разкриване", { exact: true }).click();
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  const flat = player.locator(".render-player .map-canvas");
  await expect(flat).toHaveAttribute("data-fog", "2");
  await expect(player.locator(".map-token")).toHaveCount(edited.tokens.length);
  const [flatLeft, flatRight] = await imageStats();
  expect(flatLeft).toBeGreaterThan(500);
  expect(flatRight).toBe(0);
  await page.getByRole("button", { name: "Скрий всичко", exact: true }).click();
  await expect(flat).toHaveAttribute("data-fog", "3");
  await expect(player.locator(".map-token")).toHaveCount(0);
  expect(await imageStats()).toEqual([0, 0]);
  expect(errors).toEqual([]);
});
async function openLake(page: Page, request: APIRequestContext) {
  test.setTimeout(110_000);
  const errors: string[] = [];
  const watch = (p: Page) => {
    p.on("pageerror", (error) => errors.push(error.message));
    p.on("console", (m) => {
      if (m.type() === "error") errors.push(m.location().url + " " + m.text());
    });
  };
  watch(page);
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Downfall " + Date.now() } })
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
  await page.locator(".lake-feature").click({ timeout: 45000 });
  const gm = page.locator(".living-gm");
  await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  const doll = gm.locator('[data-piece="clapperclaw"]');
  await expect(gm.locator("[data-piece]")).toHaveCount(89);
  await expect(doll).toContainText("Мост");
  return { gm, doll, watch, errors };
}
test("Murky Lake zooms to every site, follows the washing and isolates the bridge", async ({
  page,
  context,
  request
}, info) => {
  const { gm, watch, errors } = await openLake(page, request);
  const visit = gm.getByLabel("Локация в Downfall");
  for (let i = 1; i <= 19; i++) {
    await visit.selectOption("D" + i);
    await expect(gm.locator("canvas")).toHaveAttribute("data-section", "D" + i);
    await nextFrames(page);
    if ([2, 4, 10, 12, 13, 16, 19].includes(i))
      await gm.screenshot({ path: info.outputPath("gm-D" + i + ".jpg") });
  }
  await gm.getByRole("button", { name: "D4–D6", exact: true }).click();
  await expect(gm.locator("canvas")).toHaveAttribute("data-section", "close");
  await nextFrames(page);
  await gm.screenshot({ path: info.outputPath("isolated.jpg") });
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  const rail = page.locator(".flow-play-rail");
  const player = await context.newPage();
  watch(player);
  await player.goto("/player");
  const board = player.locator(".living-player");
  await expect(board).toHaveAttribute("data-ready", "true", { timeout: 30000 });
  const go = rail.getByLabel("Локация в Downfall");
  const take = async (name: string) => {
    await expect(board.locator("canvas")).toHaveAttribute("data-section", name);
    await nextFrames(player, 6);
    await player.screenshot({ path: info.outputPath(name + ".jpg"), quality: 96 });
  };
  await take("lake");
  for (const name of ["route", "D12", "D2", "D13", "close"]) {
    await go.selectOption(name);
    await take(name);
  }
  await expect(gm.locator("canvas")).toHaveAttribute("data-section", "close");
  await page.getByText("Мъгла и разкриване", { exact: true }).click();
  await page.getByRole("button", { name: "Започни със скрита карта" }).click();
  await expect(board.locator("canvas")).toHaveAttribute("data-fog", "1", { timeout: 15000 });
  await go.selectOption("route");
  await take("route");
  await page.getByRole("button", { name: "Разкрий всичко", exact: true }).click();
  await expect(board.locator("canvas")).toHaveAttribute("data-fog", "2", { timeout: 15000 });
  await take("route");
  expect(errors).toEqual([]);
});

test("Cottage keeps a visitor through the balcony, upper floor, lake and garden", async ({
  page,
  context,
  request
}, info) => {
  const { gm, doll, watch, errors } = await openLake(page, request);
  const rail = page.locator(".flow-play-rail");
  const gate = gm.getByLabel("Вход на колибата");
  const visit = gm.locator(".threshold-cross");
  const publish = page.getByRole("button", { name: "Покажи на играчите", exact: true });
  await publish.click();
  const player = await context.newPage();
  watch(player);
  await player.goto("/player");
  const screen = player.locator(".living-player canvas");
  await expect(screen).toHaveAttribute("data-section", "lake", { timeout: 20000 });
  await gate.selectOption("D13");
  const drag = async (selector: string, endpoint: string) => {
    const target = gm.locator(selector);
    await doll.evaluate((el) => el.scrollIntoView({ block: "nearest", inline: "center" }));
    await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
    await doll.hover();
    await page.mouse.down();
    const rect = (await target.boundingBox())!;
    await page.mouse.move(rect.x + rect.width / 2, rect.y + rect.height / 2, { steps: 7 });
    await expect(target).toHaveAttribute("data-hover", "true");
    const save = page.waitForResponse((r) => r.url().endsWith("/terrain/" + endpoint));
    await page.mouse.up();
    const r = await save;
    expect(r.ok()).toBe(true);
    return r.json();
  };
  const entry = await drag(".threshold-cross", "cross");
  const original = entry.arrivals.tokens.find((t: { miniature: string }) => t.miniature === "clapperclaw");
  expect(original.surface).toBe("B6");
  await expect(doll).toHaveCount(0);
  await visit.click();
  const canvas = gm.locator("canvas");
  await expect(canvas).toHaveAttribute("data-section", "B6", { timeout: 15000 });
  await expect(screen).toHaveAttribute("data-section", "lake");
  await expect(doll).toContainText("B6");
  await expect(gm.locator("[data-piece]")).toHaveCount(42);
  await publish.click();
  await expect(screen).toHaveAttribute("data-floor", "1", { timeout: 15000 });
  const room = gm.getByLabel("Колибата на Бавлорна");
  for (let i = 1; i <= 19; i++) {
    await room.selectOption("B" + i);
    await expect(canvas).toHaveAttribute("data-section", "B" + i);
    await nextFrames(page);
  }
  await expect(screen).toHaveAttribute("data-floor", "1");
  const choose = rail.getByLabel("Колибата на Бавлорна");
  for (const key of [
    "F1",
    "F2",
    "F3",
    "B1",
    "B2",
    "eyes",
    "cistern",
    "specimens",
    "tea",
    "hooks",
    "bed",
    "south",
    "garden",
    "mouths",
    "bronze",
    "B10",
    "B11",
    "B13",
    "B14",
    "B16",
    "B17",
    "B18",
    "B19",
    "B6"
  ]) {
    await choose.selectOption(key);
    await expect(screen).toHaveAttribute("data-section", key);
    await nextFrames(player, 5);
    await player.screenshot({ path: info.outputPath(key + ".jpg"), quality: 96 });
  }
  await room.selectOption("B10");
  await gm.screenshot({ path: info.outputPath("play.jpg") });
  await gm.getByLabel("Група фигурки").selectOption("visitors");
  await expect(gm.locator("[data-piece]")).toHaveCount(1);
  await drag('[data-threshold="F2"]', "move");
  await expect(doll).toContainText("B7");

  // Uncover only the first storey, including the workshop. The identical
  // patch of floor in the attic must still be hidden on the actual projector.
  await page.getByText("Мъгла и разкриване", { exact: true }).click();
  await page.getByRole("button", { name: "Започни със скрита карта" }).click();
  await expect(screen).toHaveAttribute("data-fog", "1", { timeout: 10000 });
  for (const key of ["south", "garden"]) {
    await choose.selectOption(key);
    await expect(screen).toHaveAttribute("data-section", key);
    await nextFrames(player, 4);
    expect(await warmPixels(player)).toEqual([0, 0]);
  }
  const plan = page.locator(".fog-editor .fog-interaction");
  await plan.evaluate((el) => el.scrollIntoView({ block: "center" }));
  const bounds = (await plan.boundingBox())!;
  const paint = page.waitForResponse((r) => r.url().endsWith("/fog/operations"));
  await page.mouse.move(bounds.x + bounds.width * 0.1, bounds.y + bounds.height * 0.68);
  await page.mouse.down();
  await page.mouse.move(bounds.x + bounds.width * 0.9, bounds.y + bounds.height * 0.997, { steps: 6 });
  await page.mouse.up();
  const masked = (await (await paint).json()).player_display.payload;
  expect(masked.tokens.length).toBeGreaterThan(0);
  expect(masked.tokens.some((t: { id: string }) => t.id === original.id)).toBe(false);
  await expect(screen).toHaveAttribute("data-fog", "2");
  for (const key of [
    "eyes",
    "cistern",
    "specimens",
    "tea",
    "hooks",
    "bed",
    "B10",
    "south",
    "garden",
    "bronze",
    "B6"
  ]) {
    await choose.selectOption(key);
    await expect(screen).toHaveAttribute("data-section", key);
    await nextFrames(player, 4);
    const [left, right] = await warmPixels(player);
    if (["eyes", "cistern", "specimens", "south", "garden", "B6"].includes(key))
      expect(left + right).toBeGreaterThan(500);
    else expect(left + right).toBe(0);
  }
  await page.reload();
  await expect(doll).toContainText("B7", { timeout: 18000 });
  await gate.selectOption("D19");
  const out = await drag(".threshold-cross", "cross");
  const returned = out.arrivals.tokens.find((t: { id: string }) => t.id === original.id);
  expect(returned.surface).toBe("cottage");
  await visit.click();
  await expect(canvas).toHaveAttribute("data-section", "D12", { timeout: 15000 });
  await expect(gm.locator("[data-piece]")).toHaveCount(89);
  await expect(screen).toHaveAttribute("data-section", "B6");

  // Visit via the garden without pulling the projector off the balcony.
  await gate.selectOption("south");
  const revisit = await drag(".threshold-cross", "cross");
  expect(revisit.arrivals.tokens.find((t: { id: string }) => t.id === original.id).surface).toBe("B6");
  expect(revisit.section).toBe("south");
  await visit.click();
  await expect(canvas).toHaveAttribute("data-section", "south", { timeout: 15000 });
  await expect(screen).toHaveAttribute("data-section", "B6");
  await gm.getByRole("button", { name: "Завърти на 180°" }).click();
  await expect(canvas).toHaveAttribute("data-bearing", "171");
  await gm.getByRole("button", { name: "Отгоре" }).click();
  await doll.evaluate((el) => el.scrollIntoView({ block: "nearest", inline: "center" }));
  await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
  await doll.hover();
  await page.mouse.down();
  const box = (await canvas.boundingBox())!;
  const square = Math.min(box.height / 5.48, box.width / 13.4);
  await page.mouse.move(box.x + box.width / 2 + square, box.y + box.height / 2 + 1.5 * square, { steps: 6 });
  await expect(gm.locator(".living-hint")).toContainText("Q51");
  const moved = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
  await page.mouse.up();
  expect((await moved).ok()).toBe(true);
  await page.reload();
  await expect(doll).toContainText("Q51", { timeout: 18000 });
  expect(errors).toEqual([]);
});
