---
version: 1
slug: "web-index-html"
primary_target: "web/index.html"
related_targets: []
---

Scope: web/index.html, the whole local GM app. Mode: Operate. Built code-first.
Audience/job: one manager on a laptop deciding trades, add/drops and punts for their Yahoo NBA team; acts on Yahoo afterwards.
Constraints: plain HTML/CSS/JS single file, stdlib Python server, works offline except fonts/AI.

## Direction contract
THESIS: A data-first fantasy GM workbench at Basketball Monster density with Linear's quiet polish and Sleeper's friendliness. Refuses the dark neon sports dashboard and the KPI-tile grid.
OWN-WORLD: Cool light-grey app ground, white panels, hairline borders, one indigo accent for actions and selection only. Data colour is a diverging green/red z-score cell scale; dark theme mirrors it.
STORY: The manager opens on the matchup (am I winning, which day decides it, who to stream), moves to pickups (season adds, streams, who to drop), then trades and the season. Every switch the numbers rest on is listed where its effect shows.
FIRST VIEWPORT (Q39 target, picked Nov 28): Left nav of five rooms (Matchup, Pickups, Trades, Season | AI GM; keys 1–5). Top bar: league, one search for players and features (results inline), Aim for, punt chips, icon refresh. The app opens on Matchup: a jump row, then the score panel. Each room: jump row, then its panels in job order, nothing folded that fits. Layout detail in DESIGN.md "Navigation"; sketch docs/Q39b-sketch.html. Until Q39c ships the app has the ten-view nav of Q36.
FORM: canon (standing exit, category standard played straight), seed: seed:8715af89358b31e4. Signature move: punt dimming. Toggling a punt chip greys that column in every table and re-ranks every list at once.
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
