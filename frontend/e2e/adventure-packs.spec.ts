import { expect, test } from "@playwright/test";
import { join } from "node:path";

// Opt in on a disposable instance with the private fixtures outside the checkout.
const files = process.env.MYROLL_PACKS_DIR;
test.skip(
  !files || !process.env.PLAYWRIGHT_BASE_URL,
  "Supply a private fixture folder and a rehearsal instance"
);
test.use({
  launchOptions: { executablePath: process.env.CHROMIUM_PATH, args: ["--use-angle=metal"] },
  trace: "off"
});

test("install both releases and run separate GM and projector cameras", async ({
  page,
  context,
  request
}) => {
  test.setTimeout(150000);
  await page.goto("/gm/map");
  const modal = page.locator(".pack-modal[open]");
  async function start(file: string) {
    await page.getByRole("button", { name: "Приключения", exact: true }).first().click();
    await modal.locator('input[type="file"]').setInputFiles(join(files!, file + ".myroll"));
    const newRelease = modal.locator("section").filter({ hasText: "Заредено" });
    await expect(newRelease).toHaveCount(1, { timeout: 30000 });
    const result = page.waitForResponse((r) => r.url().endsWith("/bind"));
    await newRelease.getByRole("button", { name: "Нова маса" }).click();
    const response = await result;
    expect(response.ok()).toBeTruthy();
    const id = response.request().postDataJSON().request_id;
    await page.waitForFunction(
      (id) => JSON.parse(sessionStorage.getItem("myroll.gm.workspace.v1") ?? "null")?.campaignId === id,
      id
    );
    const data = await page.evaluate(() => JSON.parse(sessionStorage.getItem("myroll.gm.workspace.v1")!));
    await expect(page.locator(".living-gm[data-ready=true]")).toBeVisible({ timeout: 26000 });
    const scenes = "/api/campaigns/" + data.campaignId + "/scenes/" + data.sceneId + "/maps";
    const link = (await (await request.get(scenes)).json()).find((x) => x.is_active);
    const r = await request.post("/api/player-display/show-map", { data: { scene_map_id: link.id } });
    expect(r.ok()).toBeTruthy();
    return { id: link.id, api: scenes };
  }
  const first = await start("The Last Ferry");
  const gm = page.locator(".living-gm");
  await expect(gm.locator("[data-piece]")).toHaveCount(5);
  const aud = await context.newPage();
  const resources = new Set<string>();
  aud.on("request", (r) => {
    if (r.url().includes("/api/")) resources.add(r.url().split("/api/")[1].split("/")[0]);
  });
  await aud.goto("/player");
  const projected = aud.locator(".living-player[data-ready=true] canvas");
  await expect(projected).toHaveAttribute("data-section", "spot-A", { timeout: 15000 });
  const remote = page.getByLabel("Кадър на общия екран", { exact: true });
  await remote.selectOption("spot-C");
  await expect(projected).toHaveAttribute("data-section", "spot-C");
  const pos = page.getByLabel("Място в приключението");
  await pos.selectOption("beacon/R1a");
  await expect(projected).toHaveAttribute("data-section", "spot-C");
  await gm.getByRole("button", { name: "Книга", exact: true }).click();
  await expect(page.locator(".pack-reader .found-room")).toContainText("R1a");
  await page.getByLabel("Затвори книгата").click();
  await pos.selectOption("river/crossings");
  await gm.getByRole("button", { name: "Книга", exact: true }).click();
  for (const v of [1, 2, 3, 4]) {
    await page.getByLabel("Резултат от зар").selectOption(String(v));
    await expect(page.locator(".pack-reader>strong")).toHaveText(new RegExp("^" + v + " · "));
  }
  await page.getByLabel("Затвори книгата").click();
  await pos.selectOption("note/01");
  await gm.getByRole("button", { name: "Книга", exact: true }).click();
  await page.getByRole("button", { name: "Покажи бележката на играчите" }).click();
  await expect(aud.locator("body")).toContainText("панделка");
  await expect(aud.locator("body")).not.toContainText("ключ");
  await page.getByLabel("Затвори книгата").click();
  await request.post("/api/player-display/blackout");
  await request.post("/api/player-display/show-map", { data: { scene_map_id: first.id } });
  await expect(projected).toBeVisible({ timeout: 10000 });
  await page.getByRole("button", { name: "2D карта", exact: true }).click();
  await expect(page.getByRole("button", { name: "3D маса", exact: true })).toBeVisible();
  await expect(projected).toBeVisible();
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  await expect(aud.locator(".player-map .map-token")).toHaveCount(5, { timeout: 10000 });
  await page.getByRole("button", { name: "3D маса", exact: true }).click();
  await expect(page.locator(".living-gm[data-ready=true]")).toBeVisible({ timeout: 15000 });
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  await expect(projected).toBeVisible({ timeout: 15000 });
  const second = await start("Witchlight");
  await expect(projected).toHaveAttribute("data-section", "spot-C1", { timeout: 22000 });
  const area = page.getByLabel("Карта на приключението");
  await area.selectOption("farm");
  await pos.selectOption("farm/Q3");
  await expect(gm.locator("canvas")).toHaveAttribute("data-section", "spot-Q3");
  await expect(projected).toHaveAttribute("data-section", "spot-C1");
  await area.selectOption("lake");
  await pos.selectOption("lake/D12");
  await expect(gm.locator("canvas")).toHaveAttribute("data-section", "spot-D12", { timeout: 22000 });
  const lake = (await (await request.get(second.api)).json()).find((x) => x.is_active);
  await request.post("/api/player-display/show-map", { data: { scene_map_id: lake.id } });
  await remote.selectOption("spot-D12", { timeout: 22000 });
  await expect(projected).toHaveAttribute("data-section", "spot-D12", { timeout: 16000 });
  await page.getByLabel("Вход", { exact: true }).selectOption("south");
  const cast = gm.locator("[data-piece]").filter({ hasText: "Кратунчо" }).first();
  const cross = page.waitForResponse((r) => r.url().endsWith("/terrain/cross"));
  await cast.dragTo(gm.locator("[data-threshold=south]"), { steps: 12 });
  const destination = await cross;
  expect(destination.ok()).toBeTruthy();
  const result = await destination.json();
  const token = destination.request().postDataJSON().token_id;
  const arrived = await (await request.get("/api/scene-maps/" + result.destination.id + "/tokens")).json();
  expect(arrived.tokens.find((t) => t.id === token)?.surface).toBe("B6");
  await area.selectOption("house");
  await pos.selectOption("house/B6");
  await expect(projected).toHaveAttribute("data-section", "spot-D12");
  await request.post("/api/player-display/show-map", { data: { scene_map_id: result.destination.id } });
  await remote.selectOption("spot-B18", { timeout: 24000 });
  await expect(projected).toHaveAttribute("data-section", "spot-B18", { timeout: 16000 });
  expect([...resources].filter((k) => !["player-display", "boards", "figures"].includes(k))).toEqual([]);
});
