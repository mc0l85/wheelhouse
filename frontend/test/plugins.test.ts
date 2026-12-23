// The slot: which plugins mount, and what happens when one fails.
import { act, createElement as h, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PluginHealth } from "../src/api/types";
import { Guard } from "../src/plugins/Guard";
import type { Plugin, PopPlugin, ViewPlugin } from "../src/plugins/types";
import { usePlugins } from "../src/plugins/usePlugins";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
const plugin = (id: string, Badge = () => h("b", null, id)): Plugin =>
  ({ id, title: id, side: "left", Badge: Badge as PopPlugin["Badge"], Pop: (() => null) as PopPlugin["Pop"] });
const viewer: ViewPlugin = { id: "v", title: "v", label: "V", View: () => h("u", null, "view") };
const ok = (id: string): PluginHealth => ({ id, ok: true });
let root: Root, host: HTMLElement, flash: ReturnType<typeof vi.fn>, setHealth: (p?: PluginHealth[]) => void, seen: ReturnType<typeof usePlugins>;

function Probe({ built }: { built: Record<string, () => Promise<{ default: Plugin }>> }) {
  const [health, set] = useState<PluginHealth[] | undefined>(undefined);
  setHealth = set;
  seen = usePlugins(health, flash as never, built);
  const { pops, fail } = seen;
  return h("div", null, h("i", null, "terminal"), pops.map((p) => h(Guard, { key: p.id, id: p.id, onFail: fail, children: h(p.Badge, {} as never) })));
}
const show = async (built: Record<string, () => Promise<{ default: Plugin }>>, health?: PluginHealth[]) => {
  await act(async () => root.render(h(Probe, { built })));
  await act(async () => setHealth(health));
};
beforeEach(() => { host = document.createElement("div"); root = createRoot(host); flash = vi.fn(); vi.spyOn(console, "error").mockImplementation(() => {}); });
afterEach(async () => { await act(async () => root.unmount()); vi.restoreAllMocks(); });

describe("plugin slot", () => {
  it("mounts only what the server lists, and drops it when the server stops listing it", async () => {
    const extra = vi.fn(async () => ({ default: plugin("extra") }));
    await show({ "./a/index.tsx": async () => ({ default: plugin("a") }), "./extra/index.tsx": extra }, [ok("a")]);
    expect(host.textContent).toBe("terminala");
    expect(extra).not.toHaveBeenCalled();
    await act(async () => setHealth([]));
    expect(host.textContent).toBe("terminal");
    expect(flash).not.toHaveBeenCalled();
  });
  it("a view is kept apart from pop-ups, and its state says why it is not there", async () => {
    let arrive: (m: { default: Plugin }) => void = () => {};
    const built = { "./v/index.tsx": () => new Promise<{ default: Plugin }>((ok_) => { arrive = ok_; }), "./a/index.tsx": async () => ({ default: plugin("a") }) };
    await show(built, [ok("v"), ok("a")]);
    expect([seen.state("v"), seen.views.length, seen.pops.length]).toEqual(["wait", 0, 1]);
    await act(async () => arrive({ default: viewer }));
    expect([seen.state("v"), seen.views[0].id, seen.pops.length]).toEqual(["ok", "v", 1]);
    await act(async () => seen.fail("v", "it crashed"));
    expect([seen.state("v"), seen.views.length]).toEqual(["lost", 0]);
    await act(async () => setHealth([ok("a")]));
    expect(seen.state("v")).toBe("off");
  });
  it("the view on screen fails without a toast: the page has its own bar for that", async () => {
    function Quiet() { seen = usePlugins([ok("v")], flash as never, {}, "v"); return null; }
    await act(async () => root.render(h(Quiet)));
    expect([seen.state("v"), flash.mock.calls.length]).toEqual(["lost", 0]);
  });
  it("an older server without the field means no plugins", async () => {
    await show({ "./a/index.tsx": async () => ({ default: plugin("a") }) }, undefined);
    expect(host.textContent).toBe("terminal");
  });
  it.each([
    ["crashes while drawing", { "./a/index.tsx": async () => ({ default: plugin("a", () => { throw new Error("x"); }) }) }, ok("a")],
    ["file does not load", { "./a/index.tsx": async () => { throw new Error("chunk missing"); } }, ok("a")],
    ["is not in this build", {}, ok("a")],
    ["is not a plugin", { "./a/index.tsx": async () => ({ default: {} as Plugin }) }, ok("a")],
    ["failed on the server", { "./a/index.tsx": async () => ({ default: plugin("a") }) }, { id: "a", ok: false, error: "boom" }],
  ])("%s: said once, the rest of the page stays", async (_n, built, health) => {
    await show(built as never, [health as PluginHealth]);
    await act(async () => setHealth([{ ...(health as PluginHealth) }]));     // the next health poll
    expect(host.textContent).toBe("terminal");
    expect(flash).toHaveBeenCalledTimes(1);
  });
});
