# Plugins

**Experimental.** The contract may change until this line is gone.

A plugin adds a button to the top bar and a pop-up under it, and optionally some HTTP routes. It is compiled in when the
frontend is built, and switched on per machine with `HERDRWEB_PLUGINS=<id>,<id>` (empty by default). It is code you chose to
install, not a sandbox.

| Part | Where | What |
|---|---|---|
| Frontend | `frontend/src/plugins/<id>/index.tsx` | default export: a `Plugin` (see `frontend/src/plugins/types.ts`) |
| Backend, required | `backend/app/plugins/<id>/__init__.py` | `router = APIRouter()`, served at `/api/x/<id>`; may be empty |
| Revision, optional | `backend/app/plugins/<id>/REVISION` | shown in `/api/health` |

- `<id>` is lowercase letters, digits and `_`, starting with a letter.
- **The core owns the button and the pop-up frame.** `Badge` and `Pop` fill them. Buttons inside `Pop` should spread `noBlur`
  from `components/Keys`, so the terminal keeps the keyboard.
- `replacesInbox` stands in for the blocked-agents inbox. If the plugin fails, the inbox comes back.
- Routes and their dependencies must be plain `def`: an `async def` that blocks would freeze every terminal.
- Respect `writes`: the core routes refuse to send when writes are off, and a plugin's own routes must check it too.

**When something breaks:** a plugin that fails to import, load or draw is reported in `/api/health` or in one toast, and is left out.
Switching one off is `HERDRWEB_PLUGINS` plus a restart of the web service; open pages drop it at their next health check.
A plugin can still misbehave without crashing, for example by taking the keyboard focus. Review what you install.
