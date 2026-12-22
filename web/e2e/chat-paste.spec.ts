import { expect, test } from "@playwright/test";

import { fakeConfig, onRealServer, readLog, start } from "./helpers.ts";

const DESIGN = "Support agents sharing one customer case";
const PASTED = "Each case gets one owner agent that writes its state.";

test.skip(onRealServer, "the scorecard is a fake server setting");

test.beforeEach(async ({ request }) => {
  await fakeConfig(request, { reply_mode: "checked", scoring: "evaluated", scoring_delay_ms: 0 });
});

test("a paste into the chat is recorded by its length, and the scorecard counts it", async ({
  page,
  request,
}) => {
  await start(page, DESIGN);
  const box = page.getByLabel("Your message");
  await box.click();
  await page.evaluate((text) => {
    const data = new DataTransfer();
    data.setData("text/plain", text);
    document
      .getElementById("turn")
      ?.dispatchEvent(
        new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }),
      );
  }, PASTED);

  await expect
    .poll(async () => (await readLog(request, page)).find((e) => e.event.signal === "paste")?.event)
    .toMatchObject({ kind: "integrity_signal", signal: "paste", chars: PASTED.length });
  const signals = (await readLog(request, page)).filter((e) => e.event.kind === "integrity_signal");
  expect(JSON.stringify(signals)).not.toContain("owner agent");

  await page.getByRole("button", { name: "End the interview" }).click();
  const card = page.getByTestId("scorecard");
  await expect(card.locator(".scorecard-body")).toHaveAttribute("data-status", "evaluated", {
    timeout: 15_000,
  });
  await expect(card).toContainText("1 paste");
});
