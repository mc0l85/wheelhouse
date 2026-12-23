// Loads the plugins this build contains and the server has switched on.
import { useCallback, useEffect, useRef, useState } from "react";
import type { PluginHealth } from "../api/types";
import type { Plugin, PopPlugin, ViewPlugin } from "./types";

const LOAD_MS = 20000;
type Loader = () => Promise<{ default: Plugin }>;
const BUILT_IN = import.meta.glob<{ default: Plugin }>("./*/index.tsx");

export function usePlugins(health: PluginHealth[] | undefined, flash: (m: string, bad?: boolean) => void,
                           built: Record<string, Loader> = BUILT_IN, quiet = "") {     // quiet = an id whose failure the page already shows
  const [loaded, setLoaded] = useState<Record<string, Plugin>>({});
  const [failed, setFailed] = useState<Record<string, string>>({});
  const asked = useRef(new Set<string>());

  // One toast per plugin and page load; from then on it is treated as absent.
  const told = useRef(new Set<string>());
  const quietId = useRef(quiet);
  quietId.current = quiet;
  const fail = useCallback((id: string, why: string) => {
    setFailed((f) => (id in f ? f : { ...f, [id]: why }));
    if (told.current.has(id)) return;
    told.current.add(id);
    console.error(`plugin ${id}: ${why}`);
    if (id === quietId.current) return;
    flash(`${id} is not available: ${why}`, true);
  }, [flash]);

  const ids = (health ?? []).map((h) => `${h.id}:${h.ok ? "" : h.error ?? "failed"}`).join("\n");
  useEffect(() => {
    for (const h of health ?? []) {
      if (!h.ok) { fail(h.id, h.error ?? "failed on the server"); continue; }
      if (asked.current.has(h.id)) continue;
      asked.current.add(h.id);
      const load = built[`./${h.id}/index.tsx`];
      if (!load) { fail(h.id, "not in this build"); continue; }
      const slow = new Promise<never>((_, no) => setTimeout(() => no(new Error("took too long to load")), LOAD_MS));
      Promise.race([load(), slow]).then((m) => {
        const p = m.default;
        if (!p || p.id !== h.id || !(p.View || (p.Badge && p.Pop))) throw new Error("not a plugin");
        setLoaded((l) => ({ ...l, [h.id]: p }));
      }).catch((e: Error) => { console.error(e); fail(h.id, "it did not load"); });
    }
  }, [ids]);   // eslint-disable-line react-hooks/exhaustive-deps

  // The server's list decides on every health poll, so switching one off reaches pages that are already open.
  const plugins = (health ?? []).filter((h) => h.ok && loaded[h.id] && !(h.id in failed)).map((h) => loaded[h.id]);
  const views = plugins.filter((p): p is ViewPlugin => !!p.View);
  const pops = plugins.filter((p): p is PopPlugin => !p.View);
  /** "off" = the server does not list it, "wait" = still loading, "lost" = it failed. */
  const state = (id: string): "ok" | "off" | "wait" | "lost" =>
    !(health ?? []).some((h) => h.id === id) ? "off" : id in failed ? "lost" : id in loaded ? "ok" : "wait";
  return { pops, views, state, fail };
}
