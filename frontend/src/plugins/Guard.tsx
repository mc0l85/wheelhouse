// Keeps a plugin that crashes while drawing from taking the page, and the terminal, with it.
import { Component, type ReactNode } from "react";

export class Guard extends Component<{ id: string; onFail: (id: string, why: string) => void; children: ReactNode }, { dead: boolean }> {
  state = { dead: false };
  static getDerivedStateFromError() { return { dead: true }; }
  componentDidCatch(e: Error) {
    console.error(`plugin ${this.props.id}`, e);
    this.props.onFail(this.props.id, "it crashed");
  }
  render() { return this.state.dead ? null : this.props.children; }
}
