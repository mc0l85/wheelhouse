// What a plugin is. See docs/PLUGINS.md.
import type { ComponentType } from "react";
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

export interface Plugin {
  id: string;                                        // = its folder name
  title: string;                                     // the button's tooltip
  side: "left" | "right";                            // which end of the top bar
  Badge: ComponentType<PluginProps>;                 // what the button shows; the core owns the button
  Pop: ComponentType<PluginProps>;                   // what the pop-up shows; the core owns the frame
  replacesInbox?: boolean;                           // stands in for the blocked-agents inbox while it works
}
