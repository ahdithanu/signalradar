/**
 * The production container serves `dist` with `serve`, which reads
 * `serve.json` from that folder (Vite copies it there from `public/`).
 * These headers stop another site from loading the app in a hidden frame
 * to trick clicks (clickjacking). Security audit, 2026-12-31.
 */
import raw from "../../public/serve.json?raw";

type HeaderRule = { source: string; headers: { key: string; value: string }[] };

const rules: HeaderRule[] = JSON.parse(raw).headers;

function headersFor(source: string): Record<string, string> {
  const rule = rules.find((r) => r.source === source);
  return Object.fromEntries((rule?.headers ?? []).map((h) => [h.key.toLowerCase(), h.value]));
}

describe("serve.json response headers", () => {
  const all = headersFor("**");

  it("apply to every path", () => {
    expect(rules.map((r) => r.source)).toContain("**");
  });

  it("forbid framing the app on any other site", () => {
    expect(all["content-security-policy"]).toBe("frame-ancestors 'none'");
    expect(all["x-frame-options"]).toBe("DENY");
  });

  it("stop content-type sniffing and full-URL referrers", () => {
    expect(all["x-content-type-options"]).toBe("nosniff");
    expect(all["referrer-policy"]).toBe("strict-origin-when-cross-origin");
  });
});
