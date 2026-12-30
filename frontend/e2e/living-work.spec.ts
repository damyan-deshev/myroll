import { expect, test } from "@playwright/test";

test.use({
  launchOptions: {
    executablePath: process.env.CHROMIUM_PATH,
    args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
  },
  reducedMotion: "no-preference"
});

test("living boards sleep offscreen and resume safely after a fog change", async ({ page }) => {
  test.setTimeout(80000);
  await page.route("**/__work", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "<style>canvas{display:block;width:600px;height:340px}</style><canvas></canvas>"
    })
  );
  await page.goto("/__work");
  const result = await page.evaluate(async () => {
    const path = "/src/map/living/runtime.js";
    const { createBoard } = await import(/* @vite-ignore */ path);
    const layout = await (await fetch("/api/terrain/downfall-v1")).json();
    const { cols, rows, pxPerCell } = layout.grid;
    const payload = {
      terrain: "downfall-v1",
      width: cols * pxPerCell,
      height: rows * pxPerCell,
      tokens: []
    };
    const canvas = document.querySelector("canvas")!;
    // Count actual WebGL passes independently of the animation scheduler.
    const gl = canvas.getContext("webgl2", { alpha: true, antialias: true })!;
    const clear = gl.clear.bind(gl),
      draw = gl.drawElements.bind(gl);
    let frames = 0,
      depth = 0,
      draws = 0;
    gl.clear = (mask) => {
      if (gl.getParameter(gl.FRAMEBUFFER_BINDING)) depth++;
      else frames++;
      clear(mask);
    };
    gl.drawElements = (...args) => {
      draws++;
      draw(...args);
    };
    let failed = false;
    const board = await new Promise<{
      command(key: string): void;
      sync(data: unknown): void;
      dispose(): void;
    }>((ok, reject) => {
      const board = createBoard(
        canvas,
        payload,
        {
          ready: () => ok(board),
          failure: (e: unknown) => {
            failed = true;
            reject(e);
          },
          hint() {},
          locations() {}
        },
        layout
      );
    });
    function until(done: () => boolean) {
      return new Promise<void>((ok, reject) => {
        const start = performance.now();
        function step() {
          if (failed || performance.now() - start > 12000) return reject(new Error("Waiting for " + done));
          if (done()) return ok();
          requestAnimationFrame(step);
        }
        requestAnimationFrame(step);
      });
    }
    const next = async (n: number) => {
      const first = frames;
      await until(() => frames >= first + n);
    };
    const quiet = async () => {
      const f = frames,
        start = performance.now();
      await until(() => performance.now() - start > 260);
      return frames - f;
    };
    await next(3);
    const shadows = depth;
    await next(19);
    const repeats = depth - shadows;
    board.command("roofs");
    await until(() => depth > shadows);
    board.command("play");
    await next(1);
    const paused = await quiet();
    board.command("in");
    await next(1);
    const pausedAfterZoom = await quiet();
    board.command("play");
    await next(2);

    // A rig changes vertices even while its token stays on the same cell.
    const cell = layout.cells[layout.preview[0].cell];
    const moving = {
      id: "feed",
      miniature: "wolf",
      style: { opacity: 1 },
      rotation: 0,
      x: (cols / 2 + cell.x) * pxPerCell,
      y: (rows / 2 - cell.y) * pxPerCell,
      width: pxPerCell,
      height: pxPerCell,
      surface: cell.on
    };
    board.sync({ ...payload, tokens: [moving] });
    await next(2);
    const first = depth;
    await until(() => depth > first);
    board.sync(payload);
    await next(2);
    async function place(visible: boolean) {
      canvas.style.transform = visible ? "" : "translateY(200vh)";
      await new Promise<void>((ok) => {
        const observer = new IntersectionObserver((entries) => {
          if (entries.at(-1)?.isIntersecting === visible) {
            observer.disconnect();
            ok();
          }
        });
        observer.observe(canvas);
      });
    }
    await place(false);
    const offscreen = await quiet();
    const mask = document.createElement("canvas");
    mask.width = payload.width;
    mask.height = payload.height;
    const brush = mask.getContext("2d")!;
    function fog(revision: number) {
      board.sync({ ...payload, fog: { enabled: true, mask_url: mask.toDataURL(), revision } });
    }
    fog(1);
    const concealed = canvas.style.visibility;
    await place(true);
    await until(() => canvas.dataset.fog === "1");
    const count = draws;
    await next(4);
    const coveredDraws = draws - count;
    brush.fillStyle = "#fff";
    brush.fillRect(0, 0, mask.width / 2, mask.height);
    fog(2);
    await until(() => canvas.dataset.fog === "2");
    const open = draws;
    await next(4);
    const revealedDraws = draws - open;
    board.dispose();
    const disposed = await quiet();
    return {
      shadows,
      repeats,
      paused,
      pausedAfterZoom,
      offscreen,
      concealed,
      coveredDraws,
      revealedDraws,
      disposed
    };
  });
  expect(result.shadows).toBeGreaterThan(0);
  expect(result.repeats).toBe(0);
  expect(result.paused).toBe(0);
  expect(result.pausedAfterZoom).toBe(0);
  expect(result.offscreen).toBe(0);
  expect(result.concealed).toBe("hidden");
  expect(result.coveredDraws).toBe(4);
  expect(result.revealedDraws).toBeGreaterThan(4);
  expect(result.disposed).toBe(0);
});
