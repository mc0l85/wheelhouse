// What a plugin is. See docs/PLUGINS.md.
import type { ComponentType, ReactNode } from "react";
import type { Pane } from "../api/types";

export interface PluginProps {
  panes: Pane[];
  writes: boolean;                                   // false = read-only: do not offer to send
  hidden: boolean;                                   // page in the background: stop polling
  touch: boolean;
  conn: string;                                      // terminal connection state
  flash: (msg: string, bad?: boolean) => void;       // toast
  pick: (p: Pane) => void;                           // focus a pane; closes the pop-up
  close: () => void;                                 // close the pop-up
}

export interface ViewProps extends PluginProps {
  onTerminal: () => void;                            // back to the terminal
  mic: ReactNode;                                    // the dictation button, or null when read-only
}

interface Base { id: string; title: string; }        // id = its folder name; title = tooltip and messages

/** A button in the top bar and a pop-up under it. The core owns the button and the frame. */
export interface PopPlugin extends Base {
  side: "left" | "right";
  Badge: ComponentType<PluginProps>;
  Pop: ComponentType<PluginProps>;
  replacesInbox?: boolean;                           // stands in for the blocked-agents inbox while it works
  View?: undefined;
}

/** A full-screen view over the terminal, which stays connected underneath but takes no keys. */
export interface ViewPlugin extends Base {
  label: string;                                     // the top-bar button that opens it
  View: ComponentType<ViewProps>;
  Badge?: undefined;
  Pop?: undefined;
}

export type Plugin = PopPlugin | ViewPlugin;
