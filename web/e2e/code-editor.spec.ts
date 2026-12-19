import { expect, test } from "@playwright/test";

import { fakeConfig, onRealServer, readLog, start } from "./helpers.ts";

const CODING = "Fit messages into a token budget";

test.beforeEach(async ({ request }) => {
  if (!onRealServer) await fakeConfig(request, { deadline_mode: "auto", reply_mode: "checked" });
});

test("the log holds the edit history, a paste and a focus loss", async ({ page, request }) => {
  await start(page, CODING);
  const editor = page.getByTestId("code-editor");
  await expect(editor.locator(".monaco-editor")).toBeVisible();

  // A new session opens on the starter code, which is not a snapshot until the candidate edits it.
  await expect(editor.locator(".view-lines")).toContainText(
    "def fit_messages(messages, budget, count_tokens):",
  );
  expect(
    (await readLog(request, page)).filter((e) => e.event.kind === "code_snapshot"),
  ).toHaveLength(0);

  // Replace it, then pause: one snapshot after 2 seconds.
  await editor.locator(".view-lines").click();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type("def fit_messages");
  await expect
    .poll(
      async () => (await readLog(request, page)).filter((e) => e.event.kind === "code_snapshot"),
      {
        timeout: 6000,
      },
    )
    .toHaveLength(1);
  const [first] = (await readLog(request, page)).filter((e) => e.event.kind === "code_snapshot");
  expect(first?.event.code).toBe("def fit_messages");

  // A paste sends its length only. Monaco may take input through the focused element rather
  // than its textarea, so the paste goes to whatever has focus inside the editor.
  await page.evaluate(() => {
    const target = document.activeElement ?? document.querySelector(".monaco-editor textarea");
    const data = new DataTransfer();
    data.setData("text/plain", "\nx = 1");
    target?.dispatchEvent(
      new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }),
    );
  });
  await expect
    .poll(async () => (await readLog(request, page)).find((e) => e.event.signal === "paste")?.event)
    .toMatchObject({ kind: "integrity_signal", signal: "paste", chars: 6 });

  // Leaving the page and coming back is one focus loss with its length.
  await page.evaluate(() => window.dispatchEvent(new Event("blur")));
  await page.waitForTimeout(300);
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect
    .poll(
      async () =>
        (await readLog(request, page)).find((e) => e.event.signal === "focus_loss")?.event
          .duration_ms,
    )
    .toBeGreaterThanOrEqual(250);

  // The pasted code is saved too, and nothing in the log holds the pasted text as a signal.
  await expect
    .poll(
      async () =>
        (await readLog(request, page)).filter((e) => e.event.kind === "code_snapshot").at(-1)?.event
          .code,
      {
        timeout: 6000,
      },
    )
    .toBe("def fit_messages\nx = 1");
  const signals = (await readLog(request, page)).filter((e) => e.event.kind === "integrity_signal");
  expect(JSON.stringify(signals)).not.toContain("x = 1");

  // A reload opens the editor on the last snapshot.
  await page.reload();
  await expect(page.getByTestId("code-editor").locator(".view-lines")).toContainText("x = 1");
});

test("ending the interview saves the last code and locks the editor", async ({ page, request }) => {
  await start(page, CODING);
  const editor = page.getByTestId("code-editor");
  await editor.locator(".view-lines").click();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.type("pass");
  // End before the 2 second pause: the code is saved first.
  await page.getByRole("button", { name: "End the interview" }).click();
  await expect(page.getByRole("timer")).toHaveText("The interview is over.");
  const log = await readLog(request, page);
  const snapshot = log.findIndex((e) => e.event.kind === "code_snapshot");
  const ended = log.findIndex((e) => e.event.kind === "session_ended");
  expect(log[snapshot]?.event.code).toBe("pass");
  expect(snapshot).toBeLessThan(ended);
  await editor.locator(".view-lines").click();
  await page.keyboard.type("more");
  await expect(editor.locator(".view-lines")).not.toContainText("more");
});

test("ending with no edits writes no snapshot", async ({ page, request }) => {
  await start(page, CODING);
  await expect(page.getByTestId("code-editor").locator(".view-lines")).toContainText(
    "def fit_messages",
  );
  await page.getByRole("button", { name: "End the interview" }).click();
  await expect(page.getByRole("timer")).toHaveText("The interview is over.");
  expect((await readLog(request, page)).some((e) => e.event.kind === "code_snapshot")).toBe(false);
});

test("a design interview has no editor", async ({ page }) => {
  await start(page, "Support agents sharing one customer case");
  await expect(page.getByTestId("code-editor")).toHaveCount(0);
});
