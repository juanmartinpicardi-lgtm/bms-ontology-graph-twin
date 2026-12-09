# Design language

The app has one look, in Streamlit and in React. Read this before you change a style, add a page or add a
component. If a new page needs something this doesn't cover, use the nearest thing here and keep it plain. Don't
invent a new style for one page.

**Where it lives**

| | Streamlit | React (`web/`) |
|---|---|---|
| Colours | `THEME`, `NAV_THEME` in `src/projectmodel/app/shell.py`; `.streamlit/config.toml` | `web/src/styles/tokens.css` |
| Components | `chrome_css()` in `shell.py` | `web/src/styles/base.css`, `components.css` |
| Data grid | `st.dataframe` (config.toml) | `web/src/styles/grid.ts` (AG Grid) |
| 3D viewers, standalone views | `?theme=light|dark` on their URL | the same pages, same parameter |

The two must agree. If you change a value on one side, change it on the other side too.

## The name

The app is called **Graph Builder**, in both apps and everywhere it names itself to the user or the agent. That
covers the top bar (`APP_NAME` in `shell.py`, `Shell.tsx`), the browser tab (`st.set_page_config`, `index.html`,
`state.tsx`), the agent's prompts (`ai/prompts/agent_*.md`, `agent/foundations.py`), the API title and the default
author of generated files. In the top bar it's the mark, then the name in 13px capitals set wide (0.32em), the second word quieter. The mark is the letter G drawn as one path with cut corners that ends on a square node, in the bar's text colour with no tile (`Mark` in `web/src/auth/Login.tsx`, `TOP_BAR` in `shell.py`, the favicon in `index.html`). "Project Model" is
only the codebase's name (`projectmodel`, README); don't show it to users.

## The rules

1. **Dark first.** Dark is the default theme. Light is the same design with light values, not a different design.
2. **A black top bar and rail.** In light mode both are white, with a thin grey line where they meet the page. On the
   rail, the open page is a grey tile with a 4px blue bar on its left. Rail icons are thin outlines.
3. **Flat, outlined panels.** Cards (`#252525`) sit on the page (`#202020`) with a 1px grey outline (`#585858`).
   Panels have no shadow and no gradient. The only gradient is the band under the folder tabs.
4. **One accent.** Light blue: `#7CC1FA` in dark, `#1792E5` in light. Use it for the selected tab's underline, links,
   count pills, primary and secondary buttons, focus and the selected row. Don't add another accent colour.
5. **Near-square corners.** Everything is 4px. Only pills (counts) and avatars are round.
6. **No shadows.** The one exception is floating layers: popovers, the command palette and toasts. They use
   `--shadow-lg`, as Streamlit's popover does. A card never gets a shadow, even on hover. On hover, the outline
   brightens.
7. **Roobert, regular weights.** The body is 14px/20px at 400. Headings, labels and the selected item use 500.
   Nothing is heavier than 500. A page title is 28px at 400.
8. **Thin line icons.** Lucide icons with `strokeWidth` 1.4–1.8, in the text colour. In the rail, use 20px at 1.4.
9. **Tables.** Headers are uppercase and letter-spaced, in the rows' colour. Rows have thin lines between them, with
   no stripes.
10. **Count pills.** A number next to a tab label sits in an accent pill (`.count`).
11. **Status colours mean status.** Good, warn and bad only mark data (confidence, review state, errors). Violet
    only marks "the model proposed this" and the memory pages. None of them is used for decoration.

## Tokens

Use the CSS variables. Never write a hex value, a radius or a shadow in a component or a page. If a value is
missing, add a token here and in `tokens.css`, for both themes.

### Colour

| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#202020` | `#F0F0F0` | page |
| `--surface` | `#252525` | `#FFFFFF` | cards, panels, the dock, the grid |
| `--surface-2` | `#2A2A2A` | `#F7F7F7` | a row under the pointer |
| `--surface-3` | `#303030` | `#E8E8E8` | grey tiles: badges, ghost-button hover, a selected row |
| `--sunken` | `#101010` | `#E0E0E0` | meter tracks |
| `--line` | `#454545` | `#D8D8D8` | row lines, dividers |
| `--line-strong` | `#585858` | `#C0C0C0` | panel outlines |
| `--text` | `#F0F0F0` | `#303030` | text |
| `--text-2` | `#D0D0D0` | `#505050` | secondary text, labels |
| `--mute` | `#B0B0B0` | `#707070` | descriptions, captions |
| `--faint` | `#8A8A8A` | `#A0A0A0` | hints, group headings |
| `--accent` | `#7CC1FA` | `#1792E5` | the one accent |
| `--accent-hover` | `#A6D5FC` | `#005EAC` | accent under the pointer |
| `--accent-soft` | accent at 12% | accent at 8% | tinted background of a selected item |
| `--on-accent` | `#202020` | `#FFFFFF` | text on the accent |
| `--link` | `#7CC1FA` | `#005EAC` | links |
| `--good` | `#89B445` | `#007000` | confirmed, high confidence |
| `--warn` | `#DA8A39` | `#C98A12` | proposed, medium confidence |
| `--bad` | `#FF644C` | `#EE3124` | rejected, errors, destructive actions |
| `--violet` | `#B79CF0` | `#6F4CB8` | the model proposed this; memory |
| `--input-bg` / `--input-line` / `--input-hover` | `#202020` / `#8A8A8A` / `#C8C8C8` | `#FFF` / `#909090` / `#505050` | fields |
| `--tab` / `--tab-hover` / `--band` | `#303030` / `#3A3A3A` / `#101010` | `#E0E0E0` / `#D4D4D4` / `#FFFFFF` | folder tabs and the band under them |
| `--top-bg`, `--menu-bg` | `#000000` | `#FFFFFF` | top bar, rail |
| `--menu-hover` / `--menu-on` | `#1C1C1C` / `#404040` | `#EDEDED` / `#E0E0E0` | rail item under the pointer / open |
| `--nav-fg` / `--nav-bar` | `#FFFFFF` / `#60A5E5` | `#303030` / `#1792E5` | rail text and icons / the open page's bar |

Each `-soft` status colour is the same colour at 9–16%, used behind its text in badges and notes.

### Shape, type, spacing

| Token | Value |
|---|---|
| `--r-sm`, `--r`, `--r-lg`, `--r-xl` | 4px (all of them) |
| `--r-pill` | 999px, for count pills only |
| `--shadow-sm`, `--shadow` | `none` |
| `--shadow-lg` | `0 4px 14px rgba(0,0,0,.35)` in dark, `.14` in light. Floating layers only |
| `--fs-xs` / `--fs-sm` / `--fs` | 12 / 13 / 14px (body) |
| `--fs-md` / `--fs-lg` / `--fs-xl` / `--fs-2xl` | 16 (tabs, h3) / 20 (h2) / 24 (h1) / 28px (page title) |
| `--w` / `--w-strong` | 400 / 500 |
| `--track-caps` | 1.2px, for uppercase labels |
| `--top-h` / `--menu-w-min` / `--menu-w` | 50 / 56 / 232px, the same as Streamlit's `TOP_H` and `RAIL_W` |

## Components

All of these are classes in `components.css`. Use them as they are, and don't restyle them inside a page.

- **Top bar** (`.topbar`). The menu button fills the rail's width. Then come the app's mark (the G path, no tile) and the
  name in 13px capitals set wide. Tools on the right are plain icons in the bar's colours.
- **Rail** (`.menu`, `.menu-item`). It is always the 56px icon rail. Resting the pointer on it, or on the menu
  button, slides it out over the page to show the names one after the other; it folds when the pointer leaves and
  never stays open. The open page is `.active`: a grey tile with the blue bar.
- **Section header** (`PageFrame`, `.proj-bar.area-bar`). Outside a project every section starts with the same one
  row a project has: the section's name (16px, 500), its pages as segmented tabs, then its one-line description in
  `--mute`, which gives way first when the row is narrow. There is no separate title row and no folder tabs.
- **AI edge** (`.ai-edge`, `.ai-edge.live`, `.ai-edge.clip`). Anything a model does or drives carries one thin
  outline that the assistant's colours (`--accent`, `--ai-violet`, `--ai-pink`, `--ai-amber`) travel around, slowly:
  the Agent button, the agent's composer, the agent tours, the reading stages of the build, the voice interview,
  "What is this document". `.live` (the model is working now) turns faster. It is the one place these colours are
  used besides the assistant's mark. Don't put it on anything a model doesn't touch.
- **Voice wave** (`.voice-glow`). While voice is on, soft waves in the same colours rise behind the composer and
  drift; taller while it speaks, dimmer while it works. Decoration only: the voice bar says the state in words.
- **Page title** (`.page-head h1`, `.phead h1`). 28px regular, with its description in `--mute` (pages inside a
  frame, such as the Overview stories).
- **Folder tabs** (`.tabs`, `.tab`). These are a project's pages. The tabs are grey, and the open one takes the colour
  of the band below it. The band fades into the page.
- **Project header** (`.proj-bar`, `ProjectLayout.tsx`). Inside a project there is no title row and no folder tabs:
  one row on the band colour holds the building's name (it opens the other buildings, All projects and Add a
  building), the page groups, the open group's pages, then one chip for how complete the graph is (it opens all the
  scores), the build and the model cost. Narrower than about 1500px the pages take a second row. On the digital twin
  the breadcrumb, the filters and the "what is real" badges float on the 3D view as soft groups (`.over .strip` in
  `digital_twin.html`); a narrow view hides the chips first.
- **Sub-tabs** (`.seg`). Plain labels. The open one is brighter and underlined in the accent. A count goes in a
  `.count` pill.
- **Cards** (`.card`, `.card.pad`, `.card-head`). Flat and outlined. A `.card-head h3` or `.panel-title` is a section
  title in small caps, letter-spaced.
- **Project cards** (`.lcards`, `.lcard`, React only). All projects: two wide cards a row. On the left, on the page
  colour, the building picture (`.bp`, `BuildingPicture.tsx`): plates turned 45° and seen at 60° with no
  perspective, an edge in `--faint` (from the plans) or dashed `--mute` (inferred), dots in `--good` / `--warn`,
  hollow where the place was guessed. On the right, small-caps line labels (Graph, Twin, Live) over 5px bars on
  `--sunken`. The stage tag (`.stage-tag`) is the one tinted label: the status colour's `-soft` fill, its outline
  at 35% and its text, with a 6px dot; grey while in the setup. A Cards | List choice (`.seg` sub-tabs) sits beside
  Add a building. The list (`.plist`) groups the buildings under small-caps stage titles with a status dot, in one
  outlined panel per group: each row has the name, then four steps side by side (label in `--faint` small caps
  above an 8px bar on `--sunken`, the value below), then the date, the cost, one button and ⋯. Below 1100px the
  steps and the actions go under the name.
- **Add a building** (step 0, `.s0`, React only). The frame of every setup step, no look of its own: the building's
  row with the steps left to right (`.setup-step`; a step with documents ready shows a document icon in the accent,
  a step that cannot open yet is at half opacity), the step box on the left and **Built so far** on the right
  (`.setup-split`). The step box holds Start from (small-caps label), the fields, **Where it is** under a `--line`
  rule, and a footer with Cancel, Save and close and the primary Continue. A question on the map (`.map-ask`): a
  `--surface` card with a `--line-strong` outline at the bottom centre of the map, the primary "This is the place";
  once confirmed one line with a `--good` check. The graph preview (`.gp`) shows in the Knowledge graph tab: a layer
  with documents ready in the accent, the rest a dashed `--line-strong` outline.
- **Dialogs** (`.dlg-scrim`, `.dlg`). A floating layer for a question that can't be taken back: `--scrim` behind,
  `--surface` with a `--line-strong` outline and `--shadow-lg`, the icon in `--bad`, the action a `.btn.danger`
  that stays disabled until the building's name is typed.
- **Buttons** (`.btn`).
  - The default (secondary) is outlined in the accent on a faint tint.
  - `.primary` is filled with the accent, with dark text in dark mode.
  - `.ghost` is a plain label.
  - `.danger` and `.good` are outlined in their colour.
  - All buttons use 500 weight, letter-spaced labels and 4px corners.
- **Fields** (`.input`, `label.field`). A dark fill (white in light mode) with a 1px grey outline. The outline
  brightens on hover and turns to the accent on focus. Placeholders are italic.
- **Tags** (`.badge`, `.chip`).
  - `.badge` is a small tinted label with 4px corners.
  - `.chip` is a small outlined label. A chosen one takes the accent.
- **Tables** (`table.plain`, the grid in `grid.ts`). Uppercase, letter-spaced headers in `--text`, thin row lines,
  and no stripes.
- **Selected row** (`.tree-row.on`, `.eq-row.on`, `.step-item.on`). A grey tile with a 3px accent bar on its left,
  like the rail.
- **Floating layers** (`.pop`, `.palette`, `.toast`). These are `--surface` with a `--line-strong` outline and
  `--shadow-lg`.
- **Agent dock** (`.dock`). A box of its own beside the page: a `--line-strong` outline, the panels' 4px corners, its top and bottom level with the page's boxes (it starts under the header row, whose band runs on above it). The composer is a field. The send
  button is a 4px accent square.
- **Welcome tour** (`.wn`, `web/src/welcome/`). The "what's new" layer, opened once per release (`WELCOME_VERSION`)
  and from the account menu. A veil (`--veil`) blurs the app, and an outlined panel (`--veil-panel`, `--shadow-lg`
  as a floating layer) holds a title, one chip per feature, a stage and the steps under it. The assistant's four
  colours appear only as the waves low in the panel (`--veil-wave` sets their strength) and as the AI edge of the
  stage while the agent drives it. The stage shows the app's real views of a real project, never a drawing of them. Two stages are
  the exception, because they explain a button and not a project: feedback mode (the stage carries the green edge,
  `.fb-edge`) and build with us (the AI edge, with the join screen's turning graph). Their notes are labelled as an
  example.
  On a sheet, what rules read is outlined in `--good`, what the model proposed in `--violet`, what waits for a
  person in `--warn`. Each card of the side ledger fills a 2px bar while its step runs. The tour writes nothing: a
  review answer it shows is not sent, and the one question it asks the agent leaves no conversation behind. The three veil tokens exist in React only: Streamlit has no such layer. One soft chord plays on
  opening (`sound.ts`, made with Web Audio, quiet, with a mute button that is remembered).
- **Feedback mode** (`web/src/feedback/`, `.fb-*`). The one place a second colour family is used: the feedback
  greens `--fb-1`, `--fb-2`, `--fb-3` (with `--fb-soft`, `--fb-line` and `--on-fb`). They mean "what you say is
  being noted for the product team" and appear only on: the Feedback button's travelling edge (`.fb-edge`, the AI
  edge in green), the pill in the top bar and the wave frame at the screen's four edges while the mode is on
  (`Frame.tsx`, ribbons 6 to 14px deep at rest, a little stronger while the person speaks, with one swell as the mode comes on), the hello card that opens the note-taker's panel (`.fb-hello`), a note's number and pin, and the
  interview's voice bars. Everything else in feedback is the app's own: flat outlined cards, the accent for primary
  buttons, 4px corners. The interview and the report are one full layer over the app (`.fb-layer`), not a modal.
  Entering the mode plays a short rising chime (`feedback/sound.ts`, Web Audio, quiet, silent when the welcome
  sound is muted).
  These tokens exist in React only.
- **3D viewers.** Pass the theme on the URL: `?theme=${theme}` from `useApp()`. The page's controls sit over the
  viewer on `.v3d-glass`: a flat panel at 86% opacity with no shadow.

## Do and don't

| Do | Don't |
|---|---|
| Use `var(--accent)` for the one thing that's selected or primary | Add a second brand colour, or use a status colour for decoration |
| Outline panels with `--line-strong` | Use a shadow to lift a card, even on hover |
| Use `var(--r)` (4px) | Write 6, 8, 10, 12 or 16px corners, or round a card |
| Use 400 for text and 500 for headings and labels | Use 600 or 700 |
| Use uppercase, letter-spaced table headers and section titles | Use bold, coloured or striped tables |
| Put counts in a `.count` pill | Put counts in a grey bubble |
| Reuse a class from `components.css` | Copy its rules into a page with a few values changed |
| Pass `?theme=` to every embedded view | Let an iframe pick its own theme |
| Add a token to `tokens.css` and to this page, for both themes | Write a hex value in a `.tsx` or a page's CSS |

## Screens

These show the change of 30 Nov 2026, when the React app came back to this language. The files are in
`docs/design-language/`.

| | Before | After | Streamlit |
|---|---|---|---|
| Dark | `before-dark-projects.jpg`, `before-dark-review.jpg` | `after-dark-projects.jpg`, `after-dark-review.jpg` | `streamlit-dark-projects.jpg` |
| Light | `before-light-projects.jpg`, `before-light-review.jpg` | `after-light-projects.jpg`, `after-light-review.jpg` | `streamlit-light-data.jpg`, `streamlit-light-overview.jpg` |
