---
name: Fantasy GM
description: Data-first fantasy basketball workbench. Dense stat tables, quiet chrome, one accent, a hue per room.
colors:
  bg: "oklch(97.4% 0.004 260)"
  panel: "oklch(100% 0 0)"
  panel-2: "oklch(98.6% 0.003 260)"
  line: "oklch(91.5% 0.006 260)"
  line-soft: "oklch(94.5% 0.005 260)"
  line-strong: "oklch(85% 0.008 260)"
  text: "oklch(23% 0.016 260)"
  muted: "oklch(49% 0.016 260)"
  faint: "oklch(55% 0.012 260)"
  accent: "oklch(51% 0.19 268)"
  accent-hover: "oklch(46% 0.19 268)"
  accent-soft: "oklch(95.5% 0.028 268)"
  accent-ink: "oklch(40% 0.17 268)"
  pos: "oklch(66% 0.15 152)"
  neg: "oklch(63% 0.19 24)"
  pos-ink: "oklch(42% 0.12 152)"
  neg-ink: "oklch(47% 0.17 24)"
  warn: "oklch(76% 0.14 75)"
  warn-soft: "oklch(95% 0.05 85)"
  warn-ink: "oklch(45% 0.1 70)"
  on-warn: "oklch(25% 0.06 70)"
  bg-dark: "oklch(17.5% 0.008 260)"
  panel-dark: "oklch(21% 0.009 260)"
  panel-2-dark: "oklch(23.5% 0.01 260)"
  line-dark: "oklch(29% 0.01 260)"
  line-soft-dark: "oklch(25.5% 0.01 260)"
  line-strong-dark: "oklch(36% 0.012 260)"
  text-dark: "oklch(93% 0.006 260)"
  muted-dark: "oklch(72% 0.012 260)"
  faint-dark: "oklch(64% 0.012 260)"
  accent-dark: "oklch(66% 0.17 268)"
  accent-hover-dark: "oklch(72% 0.15 268)"
  accent-soft-dark: "oklch(30% 0.06 268)"
  accent-ink-dark: "oklch(82% 0.1 268)"
  pos-dark: "oklch(62% 0.14 152)"
  neg-dark: "oklch(60% 0.17 24)"
  pos-ink-dark: "oklch(80% 0.12 152)"
  neg-ink-dark: "oklch(78% 0.13 24)"
  warn-dark: "oklch(72% 0.13 75)"
  warn-soft-dark: "oklch(30% 0.05 80)"
  room: "oklch(55% 0.15 var(--h))"
  room-soft: "oklch(95.5% 0.035 var(--h))"
  room-ink: "oklch(41% 0.14 var(--h))"
  room-dark: "oklch(72% 0.13 var(--h))"
  room-soft-dark: "oklch(30% 0.06 var(--h))"
  room-ink-dark: "oklch(85% 0.09 var(--h))"
  warn-ink-dark: "oklch(85% 0.09 80)"
typography:
  body:
    fontFamily: '"Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, "Helvetica Neue", sans-serif'
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.45
  h1:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "24px"
    fontWeight: 650
    letterSpacing: "-0.01em"
  h2:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "15px"
    fontWeight: 650
  section:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "18px"
    fontWeight: 650
    letterSpacing: "-0.01em"
  label:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "12px"
    fontWeight: 600
  stat:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "20px"
    fontWeight: 650
    letterSpacing: "-0.01em"
  stat-lg:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "34px"
    fontWeight: 700
    letterSpacing: "-0.02em"
  stat-sm:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "16px"
    fontWeight: 650
  small:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "13px"
    fontWeight: 400
  tag:
    fontFamily: "{typography.body.fontFamily}"
    fontSize: "11px"
    fontWeight: 650
rounded:
  bar: "2px"
  cell: "4px"
  control: "6px"
  panel: "8px"
  mark: "7px"
  bubble: "12px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "20px"
  xxl: "24px"
components:
  button:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "6px 12px"
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "#ffffff"
    rounded: "{rounded.control}"
    padding: "6px 12px"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  chip:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.text}"
    rounded: "{rounded.pill}"
    padding: "2px 9px"
  chip-pressed:
    backgroundColor: "{colors.text}"
    textColor: "{colors.bg}"
  panel:
    backgroundColor: "{colors.panel}"
    rounded: "{rounded.panel}"
  nav-current:
    backgroundColor: "{colors.accent-soft}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.control}"
    padding: "7px 10px"
---

# Design System: Fantasy GM

## Overview

**Creative North Star: "The quiet stat desk"**

A working tool for one fantasy manager on a laptop. It is the category standard played straight: the density of Basketball Monster, the calm of Linear, the friendliness of Sleeper. Chrome stays neutral and out of the way so the numbers carry the color.

Every screen is a left nav, a sticky top bar (league, player search, Optimize for (was Aim for, Dec 14), punt chips, an icon-only refresh), and a single column of panels. Data shows up as tables and category strips, never as KPI tiles.

**Key Characteristics:**
- Cool grey ground, white panels, hairline borders.
- One indigo accent, used only for actions and selection.
- Each room has its own hue (Q39b2), on its nav item, title tile, jump row and picked day only: a way to know where you are.
- Green/red diverging z-score cells are the main color on screen.
- Punting a category greys that column out in every table at once (the signature move).
- Light and dark themes follow the OS, from the same tokens.

## Colors

### Primary
- **Indigo accent** (`accent`, `oklch(51% 0.19 268)`): primary buttons, current nav, pressed segmented buttons, focus rings, text selection. Never decoration.

### Neutral
- **Cool ground** (`bg`), **panel** (white) and **panel-2** (sidebar, row hover): three steps of the same cool hue 260.
- **line / line-strong**: hairline borders and control outlines.
- **text / muted / faint**: primary copy, secondary copy, tertiary labels and placeholders. All three clear 4.5:1 on panel, panel-2 and bg in both themes (faint was 3.5:1 until Nov 24).

### The Dec 21 look (Martin: "the colour and everything being cluttered and not fluid"; overrides Rooms, Odds text and Do now tints below)
Neutral chrome. **Blue** = clickable or selected, nothing else. **Green / red** only where they are the answer: the win %, gains, odds bars, out tags, and category cells past half a z (`heat()` leaves about-average cells blank). A room's hue is on its nav icon while it's open, nowhere else; no title tile (the h1 is for screen readers). Tabs are underlined text; segments are a grey track with a raised pressed button; panels have a hairline and no shadow. Column meanings fold under "What the columns mean" (every `p.legend` becomes one in `render()`); Playoffs, GP, Now and Market sit behind "More columns". Optimize for and Punt are one top-bar button. A player card is a side drawer, so the page under it never moves; a redraw keeps folds, focus and scroll. Results come before settings. The CSS is one block at the end of the stylesheet.

### The Dec 21 rebuild (Martin: "make ui and frontend completely better you can fully revamp everything"; overrides the sidebar, Navigation, Day by day and the score table below)
- **Shell:** one navy bar (`oklch(25% .035 268)`, the only dark surface in light mode), 56px: mark, six rooms, search, the settings menu, refresh. Under it a sticky 46px row: the room's tabs left, `#pulse` right (odds, adds left, live games, next tip, Yahoo's age), on every page. No sidebar. Content max 1488px, 16px gaps, panels 12px radius with a hairline and no shadow. On a phone the rooms are a bottom tab bar.
- **Scoreboard:** a category per column (you, them, your odds); the side that's ahead in bold ink, the other muted. A category's header is its Play for switch. On a phone it turns on its side, a row per category.
- **Overview:** scoreboard, then both lineups (1fr) beside Do now, Streams this week and If they're in or out (372px). A later week (the Week menu): scoreboard, the same Day by day at full width, then Players (`.bd` table, one team at a time).
- **Player row:** photo (34px; 26 in dense lists, 48 in the combo, 72 on the card), name, one muted line, the number at the right. Every list of players leads with the photo.
- **A move to make on Yahoo first** (Dec 28, Martin: "thsi is so hard to see"): a full-width `warn-soft` band at the top of the panel (`ilFirst()`): what to do in 16px / 650, then each player as a 48px photo with the action over the name ("Take off IL", "Drop" in neg-ink), and a menu in place of the name where there's a choice. Never a sentence with the names inside it. Best add combos beside it: the win % at 28px, category changes as small tags, one button; the adds picker keeps its place whatever is picked.
- **Search:** results open under the box as you type, players then pages; Up / Down, Enter, Esc.
- **Trade verdict:** one line where the instructions were, so ticking players answers without a scroll; the full panel is below.
- Every tab must answer something when empty; a tab with one short form is merged into its neighbour (Drop or try a move).

### Rooms (Q39b2, picked Nov 28: Look 2, "Clean + colour")
Each room sets `--h` and gets three steps from one ramp: `room` (icon stroke), `room-soft` (current nav fill, title tile, current jump pill, picked day), `room-ink` (text on room-soft). Hues: **Matchup 55** (orange), **Pickups 190** (teal), **Trades 300** (violet), **Season 230** (blue), **AI GM 340** (pink). Kept off pos 152, neg 24, the accent 268 and warn 75 so a room's colour never reads as good, bad or clickable. Every nav icon carries its room's hue, so the five rooms are told apart at a glance; the current one also gets the fill. Never on panels, tables or buttons. The sketch: `docs/Q39b2-looks.html`.

### Data
- **pos / neg**: fill colors for z-score cells, mixed with transparency up to 50% by magnitude (`|z| / 2.5`).
- **pos-ink / neg-ink**: the text versions of the same hues for signed numbers (`+1.20`, `-0.85`). `pos` / `neg` are fills only (2.9:1 as text): odds as coloured text go through `oddsInk()` (pos-ink / neg-ink / muted), dots and bars through `oddsColor()`.
- **warn-soft / warn-ink**: data-source notices (demo data, a stale snapshot).
- **on-warn** (`--on-warn`, dark amber): text on a solid warn fill (the Chase tag), both themes (Dec 14: was a literal).
- **warn** (amber fill): the one or two categories worth chasing (the in-between ones nearest 50%, Dec 14; the rest of the middle are "Close", plain tag) (its Call tag solid amber, its row at 12%), Do now's this-week rows (12%), and the middle of the odds scale on bars. Text on it is dark amber, never white.
- **Odds bars** (Q39b2): category odds draw as a 72px, 6px-high bar on `line-soft`, filled to the odds in pos (≥65), warn (between) or neg (≤35), the same cutoffs as the Ahead / Behind calls (Martin, Dec 14), the percent beside it in pos-ink / neg-ink / muted. The match's win odds (stat-lg) and each day's "to win after it" use the same inks. Over 99 shows ">99", under 1 "<1".

### Named Rules
**The Color Has a Job Rule.** Saturated colour appears only where it encodes a number's sign and size, a primary action, how urgent something is (Do now), what's switched on (What this counts), or which room you're in (the room hue). Never as decoration.

**The Dark Mirror Rule.** Dark mode redefines the same token names under `prefers-color-scheme: dark`. Components never branch on theme.

## Typography

One system sans for everything (Segoe UI Variable on Windows), tabular numerals on the whole page so columns line up.

### Hierarchy
- **h1** 24px / 650, -0.015em: one per room, beside the room's 34px title tile (`room-soft` fill, icon in `room-ink`).
- **section** 18px / 650, -0.01em (`.sec-t`): a room's section heading where a room holds several old views (Season's Strategy, My team, League, Schedule), between the room's h1 and its panels' h2s.
- **h2** 15px / 650: panel titles.
- **body** 14px / 400.
- **label** 12px / 550, muted: table headers, category labels, panel descriptions (12.5px).
- **small** 13px: notices, toasts. **tag** 11px / 650: injury/status tags.
- **stat** 20px / 650: category rank in the strip. **stat-sm** 16px / 650: the you/them/looks-to-them numbers. **stat-lg** 34px / 700: one per screen, Matchup's win odds ("36% to win", in its odds ink, then a solid pill: Underdog neg / Favoured pos / Toss-up line).

### Named Rules
**The No Eyebrow Rule.** No kicker labels above headings. A heading plus a one-line muted description is the whole pattern.

## Layout

- Shell: 208px sidebar + fluid main, content max 1360px, 32px gutters and 28px above the title (16px on phones).
- Panels stack with a 24px gap (Q39b2; was 20). A panel is a header (title + one-line description + actions) over a body or a full-bleed table. The description says what the panel is for in one line; how it's computed goes in an instant tip on the title or the column header (see Instant tips).
- `grid2` places two panels side by side; it collapses to one column under 980px.
- Below 760px the sidebar turns into a horizontally scrolling tab row (the sync line, "Yahoo synced 5 min ago", moves under the league name in the top bar), and tables scroll inside their panel. The top bar is two rows (Dec 14, 187 → 122 px): the league (name, your team, the sync line; the format and team count are laptop-only), the search ("Player or feature") and Refresh, then Optimize for and the punt chips on one sideways-scrolling row. Matchup's category table drops its so-far → projected columns (`.m-hide`), so Category, the odds bar and Call fit 390 px. Every button is at least 32px tall, and no room scrolls sideways at page level.
- A table wider than its panel fades out on the side that has more (`.tw.more-l` / `.more-r`, a mask set from its scroll position on render, scroll and resize).

## Elevation & Depth

Flat with one soft lift: panels use `0 1px 2px` plus `0 4px 12px` at 5–6% alpha (deeper in dark mode). The top bar uses an 8px backdrop blur so content shows faintly through while scrolling. No other shadows.

## Shapes

Radii step 2 / 4 / 6 / 8 / 12 / pill: rank bars 2px, z-score cells and tags 4px, controls 6px, the brand mark 7px, panels and a room's title tile 8px, chat bubbles 12px, chips, verdict pills and Matchup's odds bars fully round.

## Components

### Buttons
Default: white with a `line-strong` border, 13px / 550, 5px 12px. Every room action is one of these or primary (Q39b2: no ghost text for an action). Primary: solid indigo. Ghost: no border, muted text, used for row actions ("Load", "Waivers"). Disabled drops to 50% opacity. A busy refresh button spins its icon.

### Chips
Punt chips and chat suggestions. Pressed punt chip inverts to text-on-bg with a strike-through, so a punted category is clear at a glance.

### Cards / Containers
Panels only. Never nest a panel in a panel: a scrolling list inside one is an inset well (`panel-2` fill, 6px radius, no border; Trades' pickers since Dec 14). Prose (panel descriptions, notes, empty states) wraps at about 85ch; a note's full-width rule stays, its right padding grows instead. Legends stay one line. A panel's header (16px 20px 12px) has no rule under it (Q39b2); its body is 20px from the sides, and a full-bleed table's first and last columns pad 20px so they line up with the title. Rules inside a panel are `line-soft`; `line` stays for the table head's underline and the panel's border. Rows are 9px 12px.

### Sidebar foot (Q39b2)
One line, "Yahoo synced 6 min ago" (the ten source times move to its title / tip). Each nav item shows its key (1–5) at the right in faint 11px.

### Do now (Q39b2)
Rows are when / what / button. Urgency tints the row: before tip and "now" at neg 8% with the when in neg-ink 650 and a neg dot; this week at warn 12% with warn-ink; later rows plain with a line-strong dot.

### What this counts (Q39b2)
Two columns of label (12px muted) over value, each with its real button. A switch that's not at its default (their stream counted, a punt, Play for, a claim, a what-if) gets an `accent-soft` fill and its value in `accent-ink`: it's a selection the numbers rest on.

### Navigation (Q39 target, picked Nov 28; built in Q39c–f)
Martin picked layout A, "Five rooms", from the Q39b sketches (Nov 28: "sure A"). He opens the app for two jobs, the matchup and waiver pickups, on a laptop. The ten views become five rooms, one per job, in this order:
- **Matchup** (key 1, opens here): the score panel first (pill, win odds, expected score, games left, the category table with its legend), then **Do now** (Dec 14: straight under the score; the add plan is one row there, "See plan"), **Day by day** (a strip of the days left, each with both sides' game counts and the win chance after it; picking a day shows both lineups below it, with an expected stream tagged), **Add plan** (who to stream and on which day, with Use this, linking to Pickups' streams; the one place its moves are listed in full), Start / sit (its preamble points to Add plan instead of repeating the moves), then **What this counts** and Last week at the foot. Today's lineup and live lines fold into Day by day's Today. Roster problems are Do now's first rows (Dec 14: the banner over Matchup is gone), and the red dot sits on Matchup's nav item.
- **Pickups** (key 2): a Season adds / This week's streams switch at the top. Season: Best adds (each row has the drop that costs least for him), with Try a move and **Who to drop** (always on the page, not only when the roster check fires) beside it, then Watchlist, Recently dropped and Hot pickups. Streams: the plan, Adds to use, Deep search, Streams may drop, every stream, other paths. This merges Waivers, Hot pickups, Who to drop and This week's Streaming adds.
- **Trades** (key 3): the builder and verdict, the finder, Offers, Saved trades, Sell high and Buy low (from Hot & cold), and Compare.
- **Season** (key 4): Strategy (should you punt, every build), My team's roster and category odds, League (standings, playoff race, periods, season so far), Schedule.
- **AI GM** (key 5).

Every room opens with a **tab row** (`.jump`, `TABS`; Dec 21, Martin: "isn't fluid or easy to use like yahoo"; until then a jump row that scrolled a 4,200 px page): each pill shows its panels only and the rest are hidden. Links to a panel (`#matchup/add-plan`, `jumpTo()`, `reveal()`) open its tab. A new panel goes in a tab in `TABS`; one left out shows on every tab. No sidebar sub-items. **What this counts** lists every switch the room's numbers rest on (their stream, punts, Play for, Streams may drop, adds to use, your pending claim, what-ifs, moves picked but not made on Yahoo), each with its value and a real button to change or undo it. **Do now** is the one place for reminders, with a time and an action on each row: lineup before the first tip, roster fixes, adds resetting, long weeks and the trade deadline. The top-bar search finds features as well as players ("drop", "stream", "claim"); its feature results show inline under the top bar, like the player card (no overlay). Every table with abbreviated headers carries a one-line legend under it (`.legend`), so no column is hover-only. Room actions are real buttons (`.btn`), not ghost text: Q37's testers read ghost buttons as bold labels. The sketch: `docs/Q39b-sketch.html`.

**Built (Q39c, Nov 28, branch `revamp`):** the five rooms (`ROOMS` in `web/index.html`), keys 1–5, a room's title (34px `room-soft` tile with its icon in `room-ink`, h1) over the jump row (`.jump`: sticky under the top bar, pills on `panel` with a `line` border, the current one `room-soft` / `room` border / `room-ink`), then its sections. Links are `#room/section`, where a section is a whole old view or a panel's id; old `#view` names still land in their room and section. The top bar's search matches features as you type and shows them as buttons in a row inside the top bar (`.finds`); Enter opens the first, Esc clears. Each nav item shows its key at the right (`kbd.key`, faint 11px).

**main's navigation (until `revamp` merges; gone from `revamp`):** sidebar buttons with an 18px stroke icon (custom SVG, 1.7 stroke). The current item gets `accent-soft` fill and `accent-ink` text. Ten views in four groups split by a hairline (`.nav-sep`, a 1px vertical line in the phone tab row), no group labels (No Eyebrow Rule): This week, My team, Strategy | Trades, Waivers, Hot & cold, Compare | Schedule, League | AI GM. Keys 1–9 and 0 open them in that order (the button's title says which). Each view switch is a history entry, so Back returns to the last view at its scroll position; an unknown `#name` lands on This week. On phones the tab row scrolls the current tab into view (Q36, Nov 24).

### Day by day (Q39b2)
A strip of the days left, each a button: day and date, games you–them at 20px (yours in pos-ink when you have more), "n% to win after it" in its odds ink. The picked day gets `room-soft` and a 2px `room` underline; both lineups show under it in two columns.

### Z-score table (signature)
Category cells are centered numbers on an inset 4px-rounded fill (`--c`) whose strength follows |z|. Punted columns get `opacity .3` + grayscale and a struck-through header. "Now" is green or red against "Value" to show hot or cold starts. A small green up or red down arrow (`i-arrow`) before "Value" marks a player whose last 14 days run far from it.

### Selectable rows
A table row that picks what another panel shows (Strategy's Every build, League's standings, Start / sit's days) is clickable as a whole (`tr.pick`, pointer cursor; its name stays a button for the keyboard) and, when picked, gets an `accent-soft` fill and `accent-ink` name (`tr.sel`). Row actions inside tables (Try, Load, Find offers) are ghost buttons with no vertical padding, so a row with one is as short as one without. A step row's follow-up line (a trade's waiver moves) sits under it in a muted sub-row, with the step's result cells spanning both.

### Player card from the top bar
The top bar's player search opens the card under the player's row when a player table on screen holds him. Otherwise the same card sits in its own panel at the top of the view (`.card-panel`, first in the column, under the top bar), closed by its Close button or a tab change. Never a modal or a popover.

### Trade pickers
Two checkable player lists (You give, You get) in an inset scroll well (panel-2, no border, Dec 14) with a sticky heading row (Player, Value; 12px muted). Value sits in a fixed 44px right-aligned column in pos / neg ink, and the lock button closes each row. A heading that needs explaining is an instant tip (below). Ticking players on both sides evaluates the deal at once; there are no per-player win % columns (tried Nov 7: a free-agent baseline read as noise).

### Compare table
Rows are numbers, columns are deals (Saved trades) or players (Compare), the row label in muted 12px. On Compare, bold marks who's ahead on each number, a muted grey sub-heading row starts each group (NBA games, Per game) and category rows are z-score cells with the chosen per-game line beside them. A punted category dims its whole row (`tr.punted-col`).

### Schedule calendar
A row per calendar week, a column per weekday, each cell a button with the number of your players who have a game and a muted note under it (`2 sit`, `3 open`, `full`). The fill follows that count minus the starting spots on the z-cell scale: red for players who'd sit, green for open spots. A day with no NBA games shows a muted dash. The picked day gets a 2px accent ring (selection) and its starters and sitters show under the table.

### Instant tips
A label that needs explaining (a panel title, a column header, a bold phrase like "3 of 4 adds left") is `tip(label, text)`: a focusable span with `data-tip` and a dotted `line-strong` underline. Hovering, tapping or focusing it shows `#tip` at once, a single fixed panel-coloured box (300px max, the panel lift shadow, 12.5px) under the label, or above it near the bottom of the window. Fixed so a sideways-scrolling table never clips it; it follows the label on scroll and hides when the view redraws. Native `title` tooltips were too slow to notice (Martin, Nov 7). playerTable's Wk, GP, Plays, Value, Now and Mkt headers carry one each, as does the shared **Trending** column (`trendCol`, Waivers' Best available and Hot pickups): "62% +8" with the change toned pos / neg, then a muted "· starts 40%" whose per-cell title holds the since-yesterday change. Tip text is plain text.

### Plain labels (Dec 14)
Visible labels say what a thing is; the API keys stay. A trade verdict is **Worth offering / Toss-up / Don't offer** (it's your offer; model.py's accept / decline). Market and Package are one **Market** line when they read the same, else Market and **As a package**, each with an instant tip. The finder's difficulties are Easy / Fair / **Looks even** (was Finesse) / Hard and its ranking control is **Goal**, so the top bar's **Optimize for** is the only "optimize". Player tables say **Playoffs** and **Market** (were PO, Mkt; the Trades pickers keep PO, glossed in their legend), the card **Worth to you** (was Your build), Who to drop **Next to cut** (was Then cut). Season's My team section is "My team (team name)". Do now's buttons to the add plan read **See plan**.

### Planned adds in lineups (Dec 14)
Your lineups (Day by day, Start / sit) list only players on your roster, never a suggested add (Dec 27). A claim you've already put in carries an accent tag (`.tag.plan`) "your claim, Tue" from the day it clears. Start / sit (Dec 27) is a picker: a strip of days, then a strip of lineups (`.mu-days.so`, the same pressed state as Day by day's days) each with one big figure, the categories still in play when there are one or two, else the chance to win, else what it changes; one bold line with what to do on Yahoo; then the lineup in slot order with a Start / Bench button on every row. An "Add ..." option is the only place a player who isn't yours appears, tagged "add". The same strip sits on Overview above the scoreboard, and the scoreboard (`board()`, on both tabs) is the lineup picked: projected finals, odds, and under each odds how far the pick moved it from the first option. Day by day's own side has the same Start / Bench button, with what the tap would do beside it. On a phone each reason moves under the name so the button stays on screen.

### Will he play? (Dec 14)
Health has one home per player: his card's **Will he play?** row, a segmented control with his current state pressed: "As reported (his tag: O · back Dec 15, or Healthy)", Plays, Sits next game, Out for season, then "Out until" with a date input in the same row (lit `accent-soft` while set). The What if form below it keeps only his line, production and minutes. Do now's game-time calls carry the short version (As reported, Plays, Sits next game). Your own players' rows in Day by day's lineups and My team's Roster carry a compact `.seg.xs` Plays / Out toggle (Out = sits his next game), the pressed one clicked again clears it; its title says it's a what-if that rebuilds every number. Planned adds and players whose game has tipped get none. The feature search answers "out", "injured", "cleared", "health", "what if", "sits" with a result that points the search box at a player. The reported tag is remembered in this browser while a what-if is on, since the card's own tag follows the what-if.

### Your pick (not made yet)
A drop picked with Use this (Who to drop) lists under the What if notice on every view, in the same `.notice` (`.notice.moves`), since it says which roster the numbers are on: "Your pick, not made on Yahoo yet: drop X. Every tab counts it; once you make it on Yahoo, the next sync clears this." with an Undo button. A pick Yahoo contradicts shows struck through with Clear. Moves made on Yahoo come in with the sync (every 15 minutes, or Refresh), so there are no buttons to record them.

### Offers
Yahoo's answer to an offer on Yahoo is text (Accepted / Declined, "on Yahoo") with a ghost Change that opens the Accepted / Declined segmented control (Yahoo reads a withdrawn offer as declined). One still open says "Waiting on Yahoo". An offer copied but sent outside Yahoo gets the segmented control straight away.

### Roster alert
**On `revamp` (Dec 14):** a roster problem is a red (`u3`) row at the top of Matchup's Do now, with its fix and a button (Who to drop, My team, Today's lineup); the `.nav .flag` dot is on Matchup. No banner. **On main:** a roster problem to fix on Yahoo (Q29: a healthy player stuck in an IL slot, too many players, an open spot) opens My team and This week as `.alert`: a panel-weight strip (panel fill, `line-strong` border, the panel lift) with a 7px `neg` dot and one or two plain sentences, the fix and a ghost button ("Who to drop") inline. Never the `warn-soft` notice, which stays for data sources, and never a coloured side border. The My team nav button carries the same dot (`.nav .flag`) while one is open.

### This week's order and folds (main; on `revamp` it's Matchup, under Navigation)
This week (where the app opens when the URL has no hash) runs Today › the score › Start / sit › Streaming adds › Last week. Last week is its one-line result with Show. In Streaming adds, the plan (adds to use, who streams may drop, the add plan) shows; Every path this week and the candidate table fold behind a ghost "More paths" in the header, as The week day by day does in Today. An open fold's ghost button turns `accent-ink` (`aria-expanded`).

### Folds (Dec 14)
A long, low-use list shows its first few rows (the ones a decision rests on) and a `.fold-foot` line under it: a muted sentence saying what's shown, then a real button, "Show all N" / "Show fewer" (`foldBtn()`, `data-act="fold"`). A second copy of something another panel already shows folds to its header with Show / Hide. Open or shut is kept in this browser (`gm.open.<key>`), like Last week's Show. Folded now: Who to drop (the 5 cheapest cuts plus any picked row), Recently dropped (the 5 newest), Schedule's Your players (My team's Roster is the main copy). Never fold a panel's decision (the score, Do now, the add plan, a verdict).

### Play for (Matchup's score panel; This week on main)
One 9-category chip row in the score panel, under the category table (the only one besides the top bar's punt chips): pick categories, then a 2-option segmented control, "Lean on them (×2)" (weights ×2, the rest at 1) or "Only them" (those categories only), and a ghost Clear. Start / sit, Streaming adds, the plan and Today follow it; Win, Score and the odds stay real. A punted category's chip is dimmed and disabled. Kept in this browser (`weekFocus`).

### Horizons
Every add/drop suggestion names its horizon: My team's Worth doing now starts each row with a muted "Season" or "This week" (the week row is This week's add plan, from what /api/week already returned), Pickups' gain columns say Season, This week's say This week.

### Today panel
On `revamp` it's Day by day's Today (Q39d). On main, This week's first panel (Q31): a header line with tonight's games and the first tip, an unordered to-do list (`.todo`) of what to do before tip, then both lineups as two tables side by side (`.tonight`, a hairline between, one column under 980px). A player's live line is two lines in 12.5px: counting stats with points bold, then shooting in muted. Plays drops out once every game on that side has tipped. Tonight's totals are a category-column table (`so far / expected`), and **The week day by day** is a ghost button in the header that unfolds a day table under it, each category a dot and percentage on the odds scale. Punt dimming on every category column. On a day with no games the panel is just its header.

### Category strip
Equal columns per category: label, rank `n / 12`, signed total, and a 4px bar. The bar is green in the top 40%, red in the bottom 35%, grey between.

## Do's and Don'ts

### Do:
- Do show the reason with every verdict: per-category deltas next to the net number.
- Do show both sides of a trade (you, them, the market).
- Do use empty states that explain what the panel will show and how to fill it.
- Do keep transitions at 120–200ms and only on state changes.

### Don't:
- Don't add KPI tile grids or hero metrics.
- Don't use the accent for decoration, status or data.
- Don't use emoji or Unicode glyphs as icons; draw them in the sprite.
- Don't open a modal for anything; everything is inline.
- Don't hide a feature behind a hover or a conditional panel (Q39: the day-by-day lineups, the stream switch and the claim switch were all found by asking).
- Don't fold a decision; do fold a long tail (Dec 14, Martin: rooms ran 4–8k px). See Folds.
