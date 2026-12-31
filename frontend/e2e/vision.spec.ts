import { test, expect } from "@playwright/test";
import { WORKSPACE_SELECTION_KEY } from "../src/workspaceSelection";
const api = process.env.MYROLL_E2E_API_BASE ?? "http://127.0.0.1:8000";
test.use({
  launchOptions: {
    executablePath: process.env.CHROMIUM_PATH,
    args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
  }
});

for (const stage of ["court", "house", "lake", "downfall", "carnival"]) {
  test(
    "automatic vision on " + stage + " and its player projection",
    async ({ page, context, request }, info) => {
      test.setTimeout(110000);
      const errors: string[] = [];
      context.on("weberror", (e) => errors.push(e.error().message));
      context.on("console", (m) => {
        if (m.type() === "error") errors.push(m.text());
      });
      const campaign = await (
        await request.post(api + "/api/campaigns", { data: { name: "Sight " + Date.now() } })
      ).json();
      const scene = await (
        await request.post(api + "/api/campaigns/" + campaign.id + "/scenes", { data: { title: "Sight" } })
      ).json();
      await page.addInitScript(
        ({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)),
        {
          key: WORKSPACE_SELECTION_KEY,
          selection: { campaignId: campaign.id, sessionId: null, sceneId: scene.id }
        }
      );
      await page.goto("/gm/map");
      await page.getByRole("button", { name: "Добави карта", exact: true }).click();
      await page
        .locator(
          stage === "court"
            ? ".living-feature"
            : stage === "downfall"
              ? ".downfall-feature:has-text('Даунфол · D4')"
              : stage === "carnival"
                ? ".downfall-feature:has-text('Карнавалът')"
                : "." + stage + "-feature"
        )
        .first()
        .click({ timeout: 40000 });
      const gm = page.locator(".living-gm");
      await expect(gm).toHaveAttribute("data-ready", "true", { timeout: 30000 });
      if (stage === "court") {
        await gm.getByRole("button", { name: "Добави 4 видими фигури" }).click();
        await expect(gm.locator('[data-piece="azure"]')).toContainText("Двор");
      }
      const enter = page.getByRole("button", { name: "Зрение и светлина", exact: true });
      const dialog = page.getByRole("dialog", { name: "Зрение и светлина" });
      await expect(page.locator(".vision-row")).toContainText("Ръчно");
      await enter.click();
      const pick = dialog.getByLabel("Фигурка за зрение");
      const name = stage === "court" ? "Маг" : stage === "house" ? "Бавлорна" : "Кратунчо";
      await expect(pick).toBeVisible();
      const options = await pick.locator("option").allTextContents();
      expect(options.length).toBeGreaterThan(0);
      await pick.selectOption({
        index: Math.max(
          0,
          options.findIndex((o) => o.includes(name))
        )
      });
      const id = await pick.inputValue();
      await dialog.getByText("Група", { exact: true }).click();
      await dialog.getByLabel("Споделя зрение").check();
      await dialog.getByRole("button", { name: "Тъмнина", exact: true }).click();
      await dialog.getByLabel("Тъмнозрение", { exact: true }).fill(stage === "lake" ? "75" : "30");
      await expect(dialog.locator("footer")).toContainText(/Видими фигурки · [1-9]/);
      await dialog.screenshot({ path: info.outputPath("editor.png") });
      const saved = page.waitForResponse(
        (r) => r.request().method() === "PUT" && r.url().endsWith("/vision")
      );
      await dialog.getByRole("button", { name: "Приложи" }).click();
      expect((await saved).ok()).toBe(true);
      const publish = async () => {
        const wait = page.waitForResponse((r) => r.url().includes("/player-display/show-map"));
        await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
        return (await (await wait).json()).payload;
      };
      const payload = await publish();
      expect(payload.fog.sight).toBeTruthy();
      expect(payload.tokens.find((t: { id: string }) => t.id === id).tone).toBe(3);
      expect(payload.tokens.length).toBeLessThan(options.length);
      const player = await context.newPage();
      await player.goto("/player");
      const screen = player.locator(".living-player canvas");
      await expect(screen).toHaveAttribute("data-fog", String(payload.fog.revision), { timeout: 20000 });
      if (stage === "house") {
        await player.getByLabel("Колибата на Бавлорна").selectOption("B10");
        await expect(screen).toHaveAttribute("data-section", "B10");
      }
      if (stage === "downfall" || stage === "lake") {
        expect(payload.terrain).toBe(stage === "lake" ? "downfall-lake-v1" : "downfall-v1");
        if (stage === "lake") await player.getByLabel("Локация в Даунфол").selectOption("D5");
      }
      await player.mouse.move(0, 0);
      await player.screenshot({ path: info.outputPath("night.png") });
      await player.getByRole("button", { name: "Завърти на 180°" }).click();
      await expect(screen).toHaveAttribute("data-fog", String(payload.fog.revision));
      await page.bringToFront();
      if (stage === "court") {
        const canvas = gm.locator("canvas");
        await gm.getByRole("button", { name: "Отгоре" }).click();
        const drag = async () => {
          await gm.evaluate((el) => el.scrollIntoView({ block: "center" }));
          const b = (await canvas.boundingBox())!,
            scale = Math.min(b.width / 25.4, b.height / 19.5);
          const mage = (await gm.locator('[data-piece="azure"]').boundingBox())!;
          await page.mouse.move(mage.x + 12, mage.y + 10);
          await page.mouse.down();
          await page.mouse.move(b.x + b.width / 2 - 1.5 * scale, b.y + b.height / 2 - 0.5 * scale, {
            steps: 5
          });
          await expect(page.locator(".vision-peek")).toBeVisible();
          await expect(screen).toHaveAttribute("data-fog", String(payload.fog.revision));
        };
        await drag();
        await page.keyboard.press("Escape");
        await page.mouse.up();
        await expect(page.locator(".vision-peek")).toHaveCount(0);
        await drag();
        await page.keyboard.press("Tab");
        const moved = page.waitForResponse((r) => r.url().endsWith("/terrain/move"));
        await page.mouse.up();
        const after = (await (await moved).json()).player_display.payload;
        expect(after.fog.revision).not.toEqual(payload.fog.revision);
        await player.bringToFront();
        await expect(screen).toHaveAttribute("data-fog", String(after.fog.revision));
        await player.screenshot({ path: info.outputPath("after.png") });
        await page.bringToFront();
      }
      if (stage === "court") {
        await enter.click();
        await dialog.getByLabel("Носен източник").selectOption("light");
        await dialog.getByLabel("Инструмент").selectOption("magic");
        const plan = dialog.locator(".vision-sheet svg");
        const bbox = (await plan.boundingBox())!;
        await plan.click({ position: { x: bbox.width * 0.64, y: bbox.height * 0.52 } });
        const put = page.waitForResponse(
          (r) => r.request().method() === "PUT" && r.url().endsWith("/vision")
        );
        await dialog.getByRole("button", { name: "Приложи" }).click();
        const res = (await (await put).json()).player_display.payload;
        const tones = Buffer.from(res.fog.sight.data, "base64").filter((_, i) => !(i % 2));
        expect(tones.includes(5) && tones.includes(4) && tones.includes(0)).toBe(true);
        await player.bringToFront();
        await expect(screen).toHaveAttribute("data-fog", String(res.fog.revision));
        await player.screenshot({ path: info.outputPath("torch.png") });
        await page.bringToFront();
      }
      await page.getByRole("button", { name: "2D карта", exact: true }).click();
      await expect(gm).toHaveCount(0);
      let bridge;
      if (stage === "court") {
        // The GM is on the plan while the audience still sees the 3D board.
        await enter.click();
        await dialog.getByRole("button", { name: "Един герой" }).click();
        await pick.selectOption({ label: "Страж" });
        await dialog.getByLabel("Запомни изследваните места").uncheck();
        await dialog.getByRole("button", { name: "Светло", exact: true }).click();
        await dialog.getByLabel("Предел на видимостта · фута").fill("10");
        await expect(dialog.locator("footer")).toContainText("3D · Наблюдатели · 1");
        await expect(dialog.locator("footer")).toContainText("Видими фигурки · 1");
        const guard = await pick.inputValue();
        const saving = page.waitForResponse(
          (r) => r.request().method() === "PUT" && r.url().endsWith("/vision")
        );
        await dialog.getByRole("button", { name: "Приложи" }).click();
        bridge = (await (await saving).json()).player_display.payload;
        expect(bridge.tokens.map((t: { id: string }) => t.id)).toEqual([guard]);
      }
      const flat = await publish();
      if (bridge) expect(flat.fog.sight).toEqual(bridge.fog.sight);
      await player.bringToFront();
      await expect(player.locator("canvas[data-fog]")).toHaveAttribute(
        "data-fog",
        String(flat.fog.revision),
        { timeout: 15000 }
      );
      if (bridge) {
        const color = await player
          .locator("canvas[data-fog]")
          .evaluate((c: HTMLCanvasElement) =>
            Array.from(c.getContext("2d")!.getImageData(800, 544, 1, 1).data)
          );
        expect(color).toEqual([115, 124, 128, 255]);
        await page.bringToFront();
        const rail = page.locator(".flow-play-rail");
        await rail.getByRole("button", { name: "Скрий", exact: true }).click();
        await expect(player.locator(".player-blackout")).toBeVisible();
        const resumed = page.waitForResponse((r) => r.url().endsWith("/player-display/show-map"));
        await rail.getByRole("button", { name: "Покажи картата", exact: true }).click();
        const response = await resumed;
        expect(response.request().postDataJSON().resume_terrain).toBe(`2d:${flat.fog.sight.layout}`);
        expect((await response.json()).payload).toEqual(flat);
        await player.bringToFront();
        await expect(player.locator("canvas[data-fog]")).toHaveAttribute(
          "data-fog",
          String(flat.fog.revision)
        );
      }
      await player.screenshot({ path: info.outputPath("plan.png") });
      expect(errors).toEqual([]);
    }
  );
}
test("an uploaded plan, GM doors, drag and remembered senses on a generic 3D table", async ({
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
    await request.post(api + "/api/campaigns", { data: { name: "Independent " + Date.now() } })
  ).json();
  const scene = await (
    await request.post(api + "/api/campaigns/" + campaign.id + "/scenes", { data: { title: "Depot" } })
  ).json();
  await page.addInitScript(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: campaign.id, sessionId: null, sceneId: scene.id }
  });
  await page.goto("/gm/map");
  await page.getByRole("button", { name: "Добави карта", exact: true }).click();
  const png = await page.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 840;
    c.height = 490;
    const ctx = c.getContext("2d")!;
    ctx.fillStyle = "#c78343";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.fillStyle = "#005e4b";
    ctx.fillRect(420, 0, 420, 490);
    return c.toDataURL().split(",")[1];
  });
  const opened = page.waitForResponse((r) => r.url().endsWith("/vision"));
  await page
    .getByLabel("Качи карта", { exact: true })
    .setInputFiles({ buffer: Buffer.from(png, "base64"), mimeType: "image/png", name: "store.png" });
  const link = (await opened).url().split("/vision")[0];
  for (const [name, x] of [
    ["Scout", 245],
    ["Otter", 595]
  ]) {
    const res = await request.post(link + "/tokens", {
      data: {
        name,
        x,
        y: 245,
        width: 50,
        height: 50,
        visibility: "player_visible",
        label_visibility: "player_visible"
      }
    });
    expect(res.ok()).toBe(true);
  }
  await page.reload();
  const enter = page.getByRole("button", { name: "Зрение и светлина", exact: true });
  const dialog = page.getByRole("dialog", { name: "Зрение и светлина" });
  await expect(page.locator(".vision-row")).toContainText("Ръчно");
  await expect(page.locator(".token-hitbox")).toHaveCount(2);
  await enter.click();
  await dialog.getByRole("button", { name: "Един герой" }).click();
  await dialog.getByLabel("Фигурка за зрение").selectOption({ label: "Scout" });
  await dialog.getByLabel("Инструмент").selectOption("door");
  const click = async (y: number) => {
    const svg = dialog.locator(".vision-sheet svg");
    const b = (await svg.boundingBox())!;
    await svg.click({ position: { x: b.width * 0.5, y: b.height * y } });
  };
  await click(2 / 7);
  await click(5 / 7);
  await expect(dialog.locator("footer")).toContainText("Видими фигурки · 1");
  const save = async () => {
    const p = page.waitForResponse((r) => r.request().method() === "PUT" && r.url().endsWith("/vision"));
    await dialog.getByRole("button", { name: "Приложи" }).click();
    expect((await p).ok()).toBeTruthy();
  };
  await save();
  const publish = async () => {
    const wait = page.waitForResponse((r) => r.url().includes("/player-display/show-map"));
    await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
    return (await (await wait).json()).payload;
  };
  const first = await publish();
  expect(first.tokens.map((t: { name: string }) => t.name)).toEqual(["Scout"]);
  const player = await context.newPage();
  await player.goto("/player");
  const screen = player.locator("canvas[data-fog]");
  await expect(screen).toHaveAttribute("data-fog", String(first.fog.revision));
  const sample = () =>
    screen.evaluate((c: HTMLCanvasElement) =>
      Array.from(c.getContext("2d")!.getImageData(600, 250, 1, 1).data)
    );
  expect(await sample()).toEqual([5, 10, 15, 255]);
  await page.bringToFront();
  await enter.click();
  await click(0.5);
  await expect(dialog.locator("footer")).toContainText("Видими фигурки · 2");
  await save();
  await player.bringToFront();
  await expect.poll(sample).toEqual([0, 94, 75, 255]);
  await page.bringToFront();
  await enter.click();
  await click(0.5);
  await save();
  await player.bringToFront();
  await expect.poll(sample).not.toEqual([0, 94, 75, 255]);
  expect(await sample()).not.toEqual([5, 10, 15, 255]);
  await page.bringToFront();
  const token = page.locator(".token-hitbox").last();
  await token.evaluate((el) => el.scrollIntoView({ block: "center" }));
  const b = (await token.boundingBox())!;
  const plan = (await page.locator(".token-interaction-layer").boundingBox())!;
  await page.mouse.move(b.x + b.width * 0.5, b.y + b.height * 0.5);
  await page.mouse.down();
  await page.mouse.move(plan.x + 0.82 * plan.width, plan.y + 0.33 * plan.height, { steps: 8 });
  await expect(page.locator(".vision-peek")).toBeVisible();
  const patch = page.waitForResponse(
    (r) => r.url().includes("/api/tokens/") && r.request().method() === "PATCH"
  );
  await page.mouse.up();
  const moved = (await (await patch).json()).player_display.payload;
  expect(moved.tokens.map((t: { name: string }) => t.name)).toEqual(["Otter", "Scout"]);
  await page.getByRole("button", { name: "3D маса", exact: true }).click();
  await expect(page.locator(".living-gm")).toHaveAttribute("data-ready", "true", { timeout: 20000 });
  const next = await publish();
  expect(next.terrain).toBe("table-v1");
  const original = Buffer.from(moved.fog.sight.data, "base64");
  expect(original.equals(Buffer.from(next.fog.sight.data, "base64"))).toBe(true);
  expect(original.filter((_, i) => !(i % 2)).includes(1)).toBe(true);
  expect(next.tokens.length).toBe(2);
  await player.bringToFront();
  await expect(player.locator(".living-player canvas")).toHaveAttribute(
    "data-fog",
    String(next.fog.revision),
    { timeout: 15000 }
  );
  await player.screenshot({ path: info.outputPath("import.png") });
  expect(errors).toEqual([]);
});
