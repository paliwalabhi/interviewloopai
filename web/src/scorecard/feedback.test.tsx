import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { FeedbackForm } from "./FeedbackForm";

describe("FeedbackForm", () => {
  it("asks for a rating from 1 to 5 and words, and sends nothing until one is picked", () => {
    const html = renderToStaticMarkup(<FeedbackForm onSend={() => Promise.resolve()} />);
    expect(html).toContain("How useful was this interview?");
    for (const n of [1, 2, 3, 4, 5]) expect(html).toContain(`value="${String(n)}"`);
    expect(html).toContain("<textarea");
    expect(html).toMatch(/<button[^>]*disabled[^>]*>Send feedback</);
  });
});
