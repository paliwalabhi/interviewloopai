import { spawnSync } from "node:child_process";
import { join } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import {
  API,
  endInterview,
  fakeConfig,
  onRealServer,
  readLog,
  sessionId,
  start,
} from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
const ROOT = join(import.meta.dirname, "..", "..");

interface Parts {
  parts: { name: string; kind: string }[];
  connections: { kind: string; source: string | null; target: string | null }[];
}

/** Runs the evaluator's own Q12a function on a scene, as the evaluator will. */
function diagramParts(scene: unknown): Parts {
  const script =
    "import json, sys\n" +
    "from interviewloop.diagram import diagram_parts\n" +
    "print(diagram_parts(json.load(sys.stdin)).model_dump_json())\n";
  const run = spawnSync("uv", ["run", "--no-sync", "python", "-I", "-c", script], {
    cwd: ROOT,
    input: JSON.stringify(scene),
    encoding: "utf8",
  });
  if (run.status !== 0) throw new Error(`diagram_parts failed: ${run.stderr}`);
  return JSON.parse(run.stdout) as Parts;
}

function canvas(page: Page) {
  return page.locator("canvas.excalidraw__canvas.interactive");
}

/** Scrolls the whole board into the window, since the mouse only reaches what is on screen. */
async function showBoard(page: Page): Promise<void> {
  await expect(canvas(page)).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("board").evaluate((el) => {
    el.scrollIntoView({ block: "start" });
  });
  await page.waitForTimeout(300); // let Excalidraw read its new position
}

/** The width of the style panel Excalidraw opens at the left while a tool is picked. */
const STYLE_PANEL = 200;

/** Where the free part of the board starts, right of the style panel. */
async function origin(page: Page): Promise<{ x: number; y: number }> {
  const box = await canvas(page).boundingBox();
  if (!box) throw new Error("The board has no canvas.");
  return { x: box.x + STYLE_PANEL, y: box.y };
}

/** Draws a labelled box with its top-left corner at (x, y) on the board. */
async function drawBox(page: Page, x: number, y: number, label: string): Promise<void> {
  const o = await origin(page);
  await page.keyboard.press("r");
  await page.mouse.move(o.x + x, o.y + y);
  await page.mouse.down();
  await page.mouse.move(o.x + x + 160, o.y + y + 80, { steps: 8 });
  await page.mouse.up();
  // Double-clicking a box starts its label.
  await page.mouse.dblclick(o.x + x + 80, o.y + y + 40);
  await page.keyboard.type(label);
  await page.keyboard.press("Escape");
}

/** Draws an arrow from one point to another, each just inside a box's edge so the arrow binds. */
async function drawArrow(page: Page, from: [number, number], to: [number, number]) {
  const o = await origin(page);
  await page.keyboard.press("a");
  await page.mouse.move(o.x + from[0], o.y + from[1]);
  await page.mouse.down();
  await page.mouse.move(o.x + to[0], o.y + to[1], { steps: 10 });
  await page.mouse.up();
  await page.keyboard.press("Escape");
}

async function waitForSave(page: Page): Promise<number> {
  const board = page.getByTestId("board");
  try {
    await expect(board).toHaveAttribute("data-last-save-ms", /\d+/, { timeout: 15_000 });
  } catch (err) {
    // Say what the board shows, so a failure in CI points at the drawing or at the save.
    const problem = await page.locator(".board-problem").allTextContents();
    const shapes = await page.locator(".excalidraw").getAttribute("class");
    console.log(
      `No save. Board message: ${JSON.stringify(problem)}. Board classes: ${String(shapes)}`,
    );
    throw err;
  }
  return Number(await board.getAttribute("data-last-save-ms"));
}

test.beforeEach(async ({ request }) => {
  if (!onRealServer) await fakeConfig(request, { reply_mode: "checked" });
});

test("a candidate draws the design and the saved scene reads as parts and connections", async ({
  page,
  request,
}) => {
  test.setTimeout(90_000);
  await start(page, DESIGN);
  await showBoard(page);
  const o = await origin(page);
  // Stay clear of Excalidraw's menu (top left), its toolbar (top centre) and its zoom and undo
  // buttons (bottom left), which sit over the canvas.
  await page.mouse.click(o.x + 600, o.y + 300);

  await drawBox(page, 40, 140, "Agent app");
  await drawBox(page, 300, 140, "Case service");
  await drawBox(page, 300, 300, "Case store");
  // Excalidraw binds an arrow end that is on or near a box's outline. The boxes have no fill, so
  // a point deep inside one is not on it.
  await drawArrow(page, [196, 180], [304, 180]);
  await drawArrow(page, [380, 216], [380, 304]);

  const saveMs = await waitForSave(page);
  console.log(`Drawing saved in ${saveMs} ms`);

  const drawings = (await readLog(request, page)).filter((e) => e.event.kind === "diagram");
  expect(drawings.length).toBeGreaterThan(0);
  const scene = drawings.at(-1)?.event.scene as Record<string, unknown>;
  expect(scene.type).toBe("excalidraw");

  const arrows = (
    scene.elements as { type: string; startBinding?: unknown; endBinding?: unknown }[]
  )
    .filter((e) => e.type === "arrow")
    .map((e) => [e.startBinding ?? null, e.endBinding ?? null]);
  console.log(`Arrow bindings: ${JSON.stringify(arrows)}`);
  const read = diagramParts(scene);
  console.log(`Q12a read: ${JSON.stringify(read)}`);
  expect(read.parts.map((p) => p.name).sort()).toEqual(["Agent app", "Case service", "Case store"]);
  expect(read.connections.map((c) => [c.kind, c.source, c.target])).toEqual(
    expect.arrayContaining([
      ["arrow", "Agent app", "Case service"],
      ["arrow", "Case service", "Case store"],
    ]),
  );

  // A reload opens the board on the saved drawing, and moving the view saves nothing new.
  await page.reload();
  await showBoard(page);
  const view = await origin(page);
  await page.mouse.move(view.x + 600, view.y + 300);
  await page.mouse.wheel(0, 200);
  await page.waitForTimeout(4000);
  const after = (await readLog(request, page)).filter((e) => e.event.kind === "diagram");
  expect(after).toHaveLength(drawings.length);

  // Ending the interview locks the board.
  await endInterview(page);
  await expect(page.getByRole("link", { name: "Start another interview" })).toBeVisible();
  await expect(page.locator(".excalidraw.excalidraw--view-mode")).toHaveCount(1);
});

test("a 200 element drawing stays responsive and saves in under 500 ms", async ({
  page,
  request,
}) => {
  test.setTimeout(90_000);
  await start(page, DESIGN);
  const elements = Array.from({ length: 200 }, (_, i) => ({
    id: `box-${String(i)}`,
    type: "rectangle",
    x: (i % 20) * 50,
    y: Math.floor(i / 20) * 50 + 400,
    width: 40,
    height: 40,
    version: 1,
    versionNonce: i + 1,
    isDeleted: false,
  }));
  const saved = await request.post(`${API}/api/sessions/${sessionId(page)}/diagram`, {
    data: { scene: { type: "excalidraw", version: 2, elements, appState: {}, files: {} } },
  });
  expect(saved.status()).toBe(201);
  await page.reload();
  await showBoard(page);
  const o = await origin(page);
  await page.mouse.click(o.x + 600, o.y + 300);

  const started = Date.now();
  await page.keyboard.press("r");
  await page.mouse.move(o.x + 150, o.y + 140);
  await page.mouse.down();
  await page.mouse.move(o.x + 350, o.y + 240, { steps: 20 });
  await page.mouse.up();
  const drawMs = Date.now() - started;
  const saveMs = await waitForSave(page);
  console.log(`200 elements: drawing one box took ${drawMs} ms, the save took ${saveMs} ms`);
  expect(saveMs).toBeLessThan(500);
  expect(drawMs).toBeLessThan(2000);

  const last = (await readLog(request, page)).filter((e) => e.event.kind === "diagram").at(-1);
  const scene = last?.event.scene as { elements: unknown[] };
  expect(scene.elements).toHaveLength(201);
});
