# Design

## Brief (`ui-quality`)

1. **Who:** a member of several workspaces, many times a day.
2. **Main task:** switch to the right workspace and always know which one is open.
3. **Must make easy, in order:** see the open workspace; switch in one click; set a colour once.
4. **Must not change:** routes, roles, what each member sees, the single-workspace header, other screens.
5. **Design source:** `web/DESIGN.md` and `web/src/design-tokens.css`. Studio has one light theme.

## Layout

- The top bar gets a first row, the workspace strip, above the screen tabs. Studio has no sidebar (`web/DESIGN.md` Layout).
- The strip shows only for two or more workspaces. One workspace keeps the old header: the name as `h1`.
- With the strip, the `h1` stays in the page for screen readers with the open workspace name.
- Each tab is a button in `nav` "Workspace": colour mark, name (truncated at 11rem, full name in `title`).
- The open tab has `aria-current`, a white surface, a dark ring, bold text and a 4px colour spine (the card spine).
- Tabs are buttons, not ARIA tabs: `Tab` moves, `Enter` or `Space` switches.

## Overflow and phone width

- From 768px the strip wraps; past two rows it scrolls inside the strip and a third row shows in part, so hidden tabs do not look absent. The open tab stays in view.
- Below 768px the strip is one row that scrolls sideways; a thin scrollbar shows. The open tab scrolls into view.
- The page itself never scrolls sideways.
- With workspace tabs, below 768px the screen tabs scroll sideways and the language list is an icon beside them, so the two share one row.
- Below 768px both rows use less padding, so the header keeps the height it had with the dropdown.

## Colour marks the shell

- A 4px bar in the open workspace colour runs across the top of the sticky top bar, on every screen.
- The open tab repeats the colour as its spine.
- Colour is never the only signal: the name, the ring and the bold text mark the open tab.
- No text sits on a workspace colour, so any custom colour keeps WCAG 2.1 AA text contrast.
- Each mark has a `on-surface-muted` ring, so a near-white colour stays visible.
- Colour changes use `--dur-state`. No new motion.

## Palette and default

- Eight `workspace-*` tokens in `web/DESIGN.md`: indigo, teal, forest, ochre, rust, crimson, violet, slate.
- The settings panel shows them as labelled radio buttons, plus **Default** and a `#rrggbb` field for a custom value.
- A workspace with no colour gets a palette colour picked from its id. The same id always gives the same colour.

## Data and access

- `workspaces.config.color`, `#rrggbb` lower case or absent. No migration.
- `services.set_workspace_color` validates the value; `ACTION_ROLES` entry is `admin`. The route has no role check.
- `GET /api/v1/auth/me` returns `color` (string or `null`) per workspace.
- `PUT /api/v1/admin/workspace-color` with `{workspace_id, color}`; `null` clears.

## Remembered workspace

- `localStorage` key `macy.lastWorkspace`, per browser. Studio uses it only when the member still belongs there.
- A switch clears the old workspace data. A late response for another workspace is dropped, so a tab never shows another workspace's data.
