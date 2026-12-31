import { test, expect } from "@playwright/test";
import { WORKSPACE_SELECTION_KEY } from "../src/workspaceSelection";

const api = process.env.MYROLL_E2E_API_BASE ?? "http://127.0.0.1:8000";
test.use({ launchOptions: { executablePath: process.env.CHROMIUM_PATH } });

test("review a private sheet, link a PC, override and restore a sense after a level up", async ({
  page,
  request
}, info) => {
  test.setTimeout(80000);
  const campaign = await (
    await request.post(api + "/api/campaigns", { data: { name: "Листове " + Date.now() } })
  ).json();
  const base = api + "/api/campaigns/" + campaign.id;
  const scene = await (await request.post(base + "/scenes", { data: { title: "Сутрин" } })).json();
  const plan = await (
    await request.post(base + "/bundled-maps", {
      data: {
        pack_id: "myroll_battle_maps_production_v1",
        asset_id: "myroll.battle_map.fantasy.core.interior.house_floor.001"
      }
    })
  ).json();
  const board = await (
    await request.post(base + "/scenes/" + scene.id + "/maps", {
      data: {
        map_id: plan.map.id,
        is_active: true,
        player_grid_visible: false
      }
    })
  ).json();
  await page.addInitScript(({ key, selection }) => sessionStorage.setItem(key, JSON.stringify(selection)), {
    key: WORKSPACE_SELECTION_KEY,
    selection: { campaignId: campaign.id, sessionId: null, sceneId: scene.id }
  });
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const open = () => page.getByRole("button", { name: "Персонажи", exact: true }).click();
  const modal = page.locator("dialog.pc-dialog");
  const field = (label: string) => modal.getByLabel(label, { exact: true });
  const read = () => modal.getByRole("button", { name: "Разчети листа" }).click();
  await page.route("**/api/llm/provider-profiles", (r) => r.fulfill({ json: { profiles: [] } }));
  await page.route("**/api/llm/options", (r) =>
    r.fulfill({
      json: {
        choices: [
          {
            id: "openai_api",
            available: true,
            default_model_id: "fixture"
          }
        ]
      }
    })
  );
  await page.route("**/character-sheets/preview", (r) =>
    r.fulfill({
      json: {
        sheet: { name: "Mira Fern", dark: 90, blindsight: 10, hp: 29, hp_max: "41", notes: "Отшелник" }
      }
    })
  );
  await page.goto("/gm/map");
  await open();
  await page.getByRole("button", { name: "Импортирай лист" }).click();
  await field("Текст от листа").fill("Mira Fern\nDarkvision 90 ft. Blindsight 10 ft.\nHP 29/41");
  await expect(modal.getByRole("button", { name: "Разчети листа" })).toBeEnabled();
  await modal.screenshot({ path: info.outputPath("import.png") });
  await read();
  await expect(field("Име")).toHaveValue("Mira Fern", { timeout: 45000 });
  await expect(field("Тъмнозрение")).toHaveValue("90");
  await expect(field("Сляпо зрение")).toHaveValue("10");
  await expect(field("Точки живот")).toHaveValue("29");
  await expect(field("Максимум ТЖ")).toHaveValue("41");
  await expect(field("Дяволски взор")).toHaveValue("");
  await expect(field("Истинско зрение")).toHaveValue("");
  await modal.screenshot({ path: info.outputPath("sheet.png") });
  expect((await (await request.get(base + "/entities")).json()).entities).toHaveLength(0);
  await field("Име").fill("Мира");
  const created = page.waitForResponse(
    (r) => r.url().endsWith("/character-sheets") && r.request().method() === "POST"
  );
  await modal.getByRole("button", { name: "Създай героя" }).click();
  const { entity } = await (await created).json();
  expect(entity).toMatchObject({ kind: "pc", name: "Мира", visibility: "private" });
  await expect(modal).toHaveCount(0);
  const token = await request.post(api + "/api/scene-maps/" + board.id + "/tokens", {
    data: {
      name: "Мира",
      x: 760,
      y: 280,
      visibility: "player_visible"
    }
  });
  expect(token.ok()).toBe(true);
  await page.goto("/gm/map");
  await page
    .locator("summary")
    .filter({ hasText: /^Жетони$/ })
    .click();
  await page.getByText("Подробности за избрания жетон", { exact: true }).click();
  await page.getByLabel("Token entity", { exact: true }).selectOption(entity.id);
  const linked = page.waitForResponse(
    (r) => r.url().includes("/api/tokens/") && r.request().method() === "PATCH"
  );
  await page.getByRole("button", { name: "Запази жетона", exact: true }).click();
  expect((await linked).ok()).toBe(true);
  const editor = page.getByRole("dialog", { name: "Зрение и светлина" });
  const enter = () => page.getByRole("button", { name: "Зрение и светлина", exact: true }).click();
  const dark = editor.getByLabel("Тъмнозрение", { exact: true });
  const apply = async () => {
    await editor.getByRole("button", { name: "Приложи" }).click();
    await expect(editor).not.toBeVisible();
  };
  await enter();
  await editor.getByRole("button", { name: "Група", exact: true }).click();
  await editor.getByLabel("Фигурка за зрение").selectOption({ label: "Мира" });
  await expect(dark).toHaveValue("90");
  await editor.getByLabel("Споделя зрение").check();
  await dark.fill("15");
  await apply();
  await open();
  await page.getByRole("button", { name: "Лист на героя" }).click();
  await expect(field("Име")).toHaveValue("Мира");
  await modal.getByRole("button", { name: "Импортирай версия" }).click();
  await page.route("**/character-sheets/preview", (r) =>
    r.fulfill({
      json: {
        sheet: { name: "Another name", dark: 120, blindsight: 20, hp: "48" }
      }
    })
  );
  await field("Текст от листа").fill("Another name, level 6");
  await read();
  await expect(field("Име")).toHaveValue("Мира");
  await expect(field("Максимум ТЖ")).toHaveValue("41");
  await modal.getByRole("button", { name: "Върни · Точки живот" }).click();
  await expect(field("Точки живот")).toHaveValue("29");
  await modal.getByRole("button", { name: "Запази листа" }).click();
  await expect(modal).toHaveCount(0);
  await page.goto("/gm/map");
  await enter();
  await expect(dark).toHaveValue("15");
  await expect(editor.getByLabel("Сляпо зрение", { exact: true })).toHaveValue("20");
  await editor.getByRole("button", { name: "Върни от листа · Тъмнозрение" }).scrollIntoViewIfNeeded();
  await editor.screenshot({ path: info.outputPath("override.png") });
  await editor.getByRole("button", { name: "Върни от листа · Тъмнозрение" }).click();
  await expect(dark).toHaveValue("120");
  await apply();
  await page.reload();
  await enter();
  await expect(dark).toHaveValue("120");
  await expect(editor.getByRole("button", { name: "Върни от листа · Тъмнозрение" })).toHaveCount(0);
  expect(errors).toEqual([]);
});
