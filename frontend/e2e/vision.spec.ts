import { test, expect, type Page, type APIRequestContext } from "@playwright/test";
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
async function uploadPlan(page: Page, request: APIRequestContext, ink: boolean) {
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
  const png = await page.evaluate((withInk) => {
    const c = document.createElement("canvas");
    c.width = 840;
    c.height = 490;
    const ctx = c.getContext("2d")!;
    ctx.fillStyle = "#c78343";
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.fillStyle = "#005e4b";
    ctx.fillRect(420, 0, 420, 490);
    if (withInk) {
      ctx.fillStyle = "white";
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.fillStyle = "black";
      ctx.fillRect(414, 0, 12, 490);
    }
    return c.toDataURL().split(",")[1];
  }, ink);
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
  return { dialog, enter };
}

test("a traced wall can be corrected or opened directly on the plan", async ({ page, request }, info) => {
  const { dialog, enter } = await uploadPlan(page, request, true);
  const wall = dialog.locator("g[data-origin=art]");
  const tools = dialog.getByLabel("Инструмент");
  const count = dialog.locator("footer");
  const ink = dialog.getByText("Стени от рисунката");
  await expect(count).toContainText("Видими фигурки · 1");
  await expect(wall).toHaveCount(3);
  await dialog.getByLabel("Покажи линиите").uncheck();
  await expect(wall).toHaveCount(0);
  await expect(count).toContainText("Видими фигурки · 1");
  await dialog.getByLabel("Покажи линиите").check();
  await ink.click();
  await expect(count).toContainText("Видими фигурки · 2");
  await ink.click();
  await expect(count).toContainText("Видими фигурки · 1");
  const clickWall = async () => {
    const svg = dialog.locator(".vision-sheet svg");
    const box = (await svg.boundingBox())!;
    await svg.click({ position: { x: box.width * 0.495, y: box.height * 0.5 } });
  };
  await tools.selectOption("erase");
  await clickWall();
  await expect(wall).toHaveCount(2);
  await expect(count).toContainText("Видими фигурки · 2");
  await dialog.getByRole("button", { name: "Възстанови преградите · 1" }).click();
  await expect(count).toContainText("Видими фигурки · 1");
  await tools.selectOption("door");
  await clickWall();
  await expect(wall.nth(1).locator("title")).toHaveText("Отвори врата");
  await tools.selectOption("inspect");
  await clickWall();
  await expect(count).toContainText("Видими фигурки · 2");
  await dialog.screenshot({ path: info.outputPath("open-door.png") });
  await dialog.getByRole("button", { name: "Приложи" }).click();
  await expect(dialog).toHaveCount(0);
  await page.reload();
  await enter.click();
  await expect(wall.nth(1).locator("title")).toHaveText("Затвори врата");
  await expect(count).toContainText("Видими фигурки · 2");
  await clickWall();
  await expect(count).toContainText("Видими фигурки · 1");
});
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
  const { dialog, enter } = await uploadPlan(page, request, false);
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

test("the house keeps its painted walls, model and character after a change of scene", async ({
  page,
  request,
  context
}, info) => {
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Дом " + Date.now() } })
  ).json();
  const base = api + "/api/campaigns/" + campaign.id;
  const hero = await (await request.post(base + "/entities", { data: { kind: "pc", name: "Кира" } })).json();
  const house = await (
    await request.post(base + "/bundled-maps", {
      data: {
        pack_id: "myroll_battle_maps_production_v1",
        asset_id: "myroll.battle_map.fantasy.core.interior.house_floor.001"
      }
    })
  ).json();
  const visit = async (title: string) => {
    const scene = await (await request.post(base + "/scenes", { data: { title } })).json();
    const board = await (
      await request.post(base + "/scenes/" + scene.id + "/maps", {
        data: { map_id: house.map.id, is_active: true, player_grid_visible: false }
      })
    ).json();
    for (const [name, col, row] of [
      ["Кира", 9, 3],
      ["Пазач", 3, 3],
      ["Лисичка", 9, 7]
    ] as const) {
      const res = await request.post(api + "/api/scene-maps/" + board.id + "/tokens", {
        data: {
          name,
          x: (col + 0.5) * 80,
          y: (row + 0.5) * 80,
          visibility: "player_visible",
          entity_id: name === "Кира" ? hero.id : null
        }
      });
      expect(res.ok()).toBe(true);
    }
    return { campaignId: campaign.id, sceneId: scene.id, sessionId: null };
  };
  const morning = await visit("Сутрин");
  const night = await visit("Вечер");
  await page.addInitScript(
    ({ key, morning }) => {
      if (!sessionStorage.getItem(key)) sessionStorage.setItem(key, JSON.stringify(morning));
    },
    { key: WORKSPACE_SELECTION_KEY, morning }
  );
  await page.goto("/gm/map");
  const enter = page.getByRole("button", { name: "Зрение и светлина", exact: true });
  const editor = page.getByRole("dialog", { name: "Зрение и светлина" });
  const pick = editor.getByLabel("Фигурка за зрение");
  const sense = editor.getByLabel("Тъмнозрение", { exact: true });
  const scenePicker = page.getByRole("combobox", { name: "Сцена", exact: true });
  await expect(scenePicker).toHaveValue(morning.sceneId);
  await enter.click();
  await editor.getByRole("button", { name: "Група", exact: true }).click();
  await pick.selectOption({ label: "Кира" });
  const shares = editor.getByLabel("Споделя зрение");
  await shares.check();
  await sense.fill("60");
  await expect(editor.locator("footer")).toContainText("Видими фигурки · 2");
  const drawing = editor.getByText("Стени от рисунката");
  await drawing.click();
  await expect(editor.locator("footer")).toContainText("Видими фигурки · 3");
  await expect(editor.locator("g[data-origin=model]").first()).toBeAttached();
  await drawing.click();
  await expect(editor.locator("footer")).toContainText("Видими фигурки · 2");
  await page.mouse.move(0, 0);
  await editor.screenshot({ path: info.outputPath("house.png") });
  await editor.getByRole("button", { name: "Приложи" }).click();
  const publication = page.waitForResponse((r) => r.url().endsWith("/player-display/show-map"));
  await page.getByRole("button", { name: "Покажи на играчите", exact: true }).click();
  const shared = (await (await publication).json()).payload;
  expect(shared.tokens).toHaveLength(2);
  expect(JSON.stringify(shared)).not.toContain("Пазач");
  const player = await context.newPage();
  await player.goto("/player");
  await expect(player.locator("canvas[data-fog]")).toHaveAttribute("data-fog", String(shared.fog.revision));
  await player.screenshot({ path: info.outputPath("table.png") });
  await page.bringToFront();
  await scenePicker.selectOption(night.sceneId);
  await expect(scenePicker).toHaveValue(night.sceneId);
  await expect(page.locator(".vision-row")).toContainText("Ръчно");
  await page.reload();
  await expect(scenePicker).toHaveValue(night.sceneId);
  await expect(page.locator(".vision-row")).toContainText("Ръчно");
  await enter.click();
  await pick.selectOption({ label: "◉ Кира" });
  await expect(shares).toBeChecked();
  await expect(sense).toHaveValue("60");
});
