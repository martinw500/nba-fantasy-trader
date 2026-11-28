# Q39 map (Nov 28, 2026)

Read-only inventory of `web/index.html` for the frontend revamp. No code was changed. Sources: CLAUDE.md, DESIGN.md, PRODUCT.md, `docs/Q37-findings.md`, `web/index.html`, and a grep of `docs/HISTORY.md` for "where", "how do i", "cant find" and "hard to". That grep's only Martin line is Nov 24 (below). The Nov 25 and Nov 28 lines are in ROADMAP.md, which this pass also read.

The app opens on **This week** when the URL has no hash. Ten views, keys 1–9 and 0, in nav order: This week, My team, Strategy, Trades, Waivers, Hot & cold, Compare, Schedule, League, AI GM. Back returns to the last view at its scroll position. `/` focuses the top-bar player search. The page never sends a trade or an add to Yahoo. Every number comes from `model.py` through the routes named here.

**Clicks** below are counted from a fresh load on This week: one nav or button press is one click. A scroll with no press is written as scroll, not as a click. Folds start closed and are not remembered (except where a row says the browser keeps the switch).

Rules that stay for the revamp (DESIGN.md, PRODUCT.md): no modals or popovers; punt dimming on every stat table; numbers only from `model.py`; one column of panels under a left nav and a sticky top bar; the page is a workbench for one manager on a laptop, used next to Yahoo.

---

## 1. Every feature and action

Shared player-table actions (any view that calls `playerTable`): the name is `card` (`openCard` → `/api/player`) and opens the card under that row. A name set with `nameBtn` is `show-card` (`showCard`): the same card under his row if a player table on screen has him, otherwise a panel at the top of the view. Column headers Wk, PO, GP, Plays, Value, Now, Mkt are `tip()` — a dotted label, the explanation only on hover, tap or focus. Now is green or red against Value (hot or cold), which nothing on the row says.

### Always on screen

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| Switch view | Left nav | On screen. Keys 1–9, 0 in the same order. Phone: the nav is a sideways tab row with no fade | `data-view` → `setView` | none |
| See which team is yours, and switch | Top bar, under the league name | On screen. A 17px-tall select on a phone (Q37 tester 3) | `#me-team` | `/api/me` |
| Find any player and open his card | Top bar search | On screen, or `/` | `#top-player` → `pickGlobal` | `/api/players` (list), `/api/player` (card) |
| Rate the season on win % or on title odds. Trades, Waivers' suggestions, Strategy and Try a move follow it. This week does not | Top bar, "Aim for" Season / Title. Only if playoff odds exist | On screen. No label for what it changes. `title` on the button only | `data-aim` → `setAim` | `/api/state?aim=title` (and the same `aim` on later posts) |
| Punt a category. Re-ranks values everywhere; This week's odds and My team's win % stay real | Top bar chips | On screen. Pressed chip is filled and struck through. Phone row scrolls; BLK and TO start off-screen with no cue (Q37) | `data-punt` → `setPunt` | `/api/state?punt=` |
| Pull Yahoo now (it also syncs every 15 min) | Top bar, icon button | On screen | `#refresh` | `/api/refresh` |
| See how old each feed is | Sidebar footer `#fetched` | Bottom of the nav. On a phone the footer is hidden; "Yahoo synced …" moves under the league name | none (text) | already in `/api/state` (`sources`) |
| Notice a what-if is on, and clear every one | Yellow notice, top of every view | On screen whenever one is set. One **Clear** / **Clear all**, no confirm | `what-clear` (no player) → `setWhat` | `/api/what` |
| Notice a drop or add you picked here but have not made on Yahoo, and undo it | Notice under the what-if, every view | On screen after **Use this** | `moved-undo` → `setMoved` | `/api/moved` |
| A roster problem (too many players, a healthy player in an IL slot, an open spot) | Alert on This week and My team. A red dot on the My team nav button | On screen on those two views, above the panels | `drops-go` → `reveal("#drops")` when the problem is a drop | `/api/state` (`check`); the button loads `/api/drops` |
| Stale Yahoo, a failed cache, or demo data | Notices above the panels | On screen when that is true | none | `/api/state` |
| The app asks every 20s whether the pull, a what-if or a plan pick changed, and every 5 min for live scores while This week is open | none | none | `setInterval` | `/api/stamp`, then `/api/state` and `/api/week` |

### This week (`viewWeek`, key 1)

Order: Today, the score (no panel title), Start / sit, Streaming adds, Last week. Points leagues get an empty state instead.

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| Load the matchup | the view | Open the app | `loadWeek` | `/api/week` |
| Pick this week's opponent, kept until the week ends | Header select | On screen only when none is saved | `#week-opp` | `/api/week` `{opponent}` |
| Retry after a load error | Error panel | Only after a failure | `week-retry` | `/api/week` |
| Tonight: games, first tip, a to-do (today's add, a lineup that doesn't match the plan, empty slots, a questionable player), both lineups, live lines | Today | First panel. Scroll starts here, so the score is below it | `todayPanel` | inside `/api/week` (`night`). The page does not call `/api/today` |
| The score and win chance after each day left, and who plays that day for both sides | Today, "The week day by day" | Ghost button in the Today header. Q37: it looks like a bold label. Then click the day row. Starts closed; forgotten on reload | `days-toggle`, then `day-open` | already in `/api/week` |
| Am I winning this week: pill (Favoured / Toss-up / Underdog at 60% and 40%), win odds, expected score, games left, Yahoo's games left | Score panel `#score` | Scroll past Today. On a phone, banners push it to ~720px (Q37) | none | `/api/week` |
| Say the opponent will not stream the open spot the model gave them. Or turn that back on | One line in the score panel, under the pill | Only if a stream is assumed, or if you already turned it off. Ghost text button in a muted sentence | `streams-toggle` | `/api/week` `{no_streams}` (kept in this browser) |
| Which categories to chase this week. Lean (×2) or only those. Lineups, streams, the plan and Today follow. Win, score and the odds stay real | Under the category table in the score panel | Scroll to the score, then the chip row. A punted chip is dimmed and disabled. Clear sits there once one is on. Kept in this browser | `focus`, `focus-mode` | `/api/week` `{weights}` or `{cats}` |
| A move the page is counting that you have not made (IL activation, a parked out player, who comes off IL) | Line under the score header | Only when one applies. **Who to drop** jumps to My team | `drops-go` | already in `/api/week` (`assumes`, `parks`, `held`) |
| Who starts each day left, and what flipping one player does | Start / sit | Third panel. Click a day row; that day's slot list opens under the table. Today's lineup is also in Today | `sit-day` | `/api/week` (`lineups`) |
| The add plan: how many adds, which days, who, the gain | Streaming adds, the body (not folded) | Fourth panel | `planRow`, `streamPlan` | `/api/week` (`plan`) |
| Spend 0, 1, 2… adds, or let the model pick | "Adds to use" in Streaming adds | Only when you have adds left and more than one path | `week-adds` | `/api/week` `{adds}` (kept) |
| Search every free agent, not just the top streams (~20s) | **Deep search** next to Adds to use | Same place. Easy to miss; it looks like a status, not a mode | `week-deep` | `/api/week` `{deep}` (kept) |
| Who a stream is allowed to drop. Pressed = may drop. The number on a chip is the season cost | "Streams may drop" chips | In Streaming adds, above the plan. No legend (Q37). **Let the model pick** shows only after you click one | `pool`, `pool-auto` | `/api/week` `{pool}` (meant to be kept; see §3) |
| Leave a free agent out of the plan. The button on a stream row is **Taken**; the chip list is how you put him back | On the plan row, and a "Taken" chip after you press it | On the plan, or on a stream row once More paths is open | `skip` | `/api/week` `{skip}` (kept) |
| See the other ways to spend the adds, and the stream candidate table. **Use this** makes one path the plan; **Undo** returns to the model's | **More paths** in the Streaming adds header | Ghost button. Starts closed. The plan itself is not behind it | `paths-toggle`, `path-use` | `/api/week` `{choose}` (the path is kept) |
| Play the week as if the pending claim were cancelled, so streams show when it is using the last add | **Show streams without the claim**, or **Ignore the claim** / **Count the claim** | The primary button is inside the "No adds left" empty state, only when a claim is the last add. If adds remain, a muted line has **Ignore the claim** instead. Martin, Nov 25: "so hard to find" | `claims-toggle` | `/api/week` `{ignore_claims}` (kept) |
| Last week's call against the result, who carried it, your adds | Last week | Bottom of the view. One line, then **Show**. Starts closed | `recap-toggle` | `/api/recap` |

### My team (`viewTeam`, key 2)

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| Rank, share of categories won, playoff chance, title chance if Aim for is Title, roster size | Header | Nav, or key 2 | `viewTeam` | `/api/state` |
| Season win % and playoff odds at each Yahoo pull, as a sparkline | Header, right side | Same. Hover a point to read that day's number. The label is the native `title`, not an instant tip | `trendsHead` | `/api/recap` (`trend`) |
| Each category's chance in a typical week, and a button that punts the ones under 35% | Category odds | First or second panel (Who to drop comes first when you must cut someone) | `apply-punt` | `/api/state?punt=` |
| Open Strategy | **Should you punt?** on that panel | One click from My team, or key 3 from anywhere | `data-go="strategy"` | `/api/strategy` once Strategy opens |
| Where one more point of a category pays most | "Cheapest to move" under the strip | Same panel, one line | none | `/api/state` (`profile.cheap`) |
| The best season adds, sell-highs, and this week's stream, each tagged Season or This week | Worth doing now | Next panel | `data-go` to Waivers or This week; **Find a buyer** is `shop` | already in `/api/state`; the week row needs `/api/week` to have loaded |
| The roster, z-scores, and who to cut when IL players return | Roster, `ilPlan` under the table | Next panel | names are `card` | `/api/state` |
| Score every drop this week, next week and the season, and pick one the rest of the app will count | Who to drop `#drops` | Only when the roster check says you have to drop someone. Otherwise the panel is not on the page. **Try** opens Waivers' Try a move. **Use this** posts the pick | `drop-try`, `moved` | `/api/drops`, `/api/move`, `/api/moved` |
| ESPN news on your players. Older items and teammates' news are folded | News | Bottom | `<details>` summaries, not `data-act` | `/api/news` |

### Strategy (`viewStrategy`, key 3)

Runs on open (`plan`), about 45 seconds, no partial result. It ignores the punt chips: it tries balanced, every single punt and six pairs. Aim for Title ranks them on title odds.

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| The verdict (punt or stay balanced), the season pick and the title pick, and the plan for the build on screen | Verdict `#strategy` | Nav. Or My team → Should you punt? | `plan` (**Compare again**) | `/api/strategy` |
| Set the top-bar punt to the verdict's build | **Punt …** / **Stop punting** next to the pill | Only when that build is not already the punt | `use-build` | `/api/state?punt=` |
| See another build's plan, buy list and sell list | Every build, the last panel. Clicking a row also scrolls back up to the plan | Scroll past Verdict, Buy list and Sell list | `plan-show` | already loaded |
| Open one step's trade on today's rosters | **Load** on a trade step | In the plan table. Disabled when an earlier trade has to happen first | `plan-load` → `loadDeal` | `/api/trade` |
| Players to buy or sell for the build on screen | Buy list, Sell list | Under the plan | **Find offers** `offers`, **Find buyers** `shop` | `/api/search` (the button runs a search) |

### Trades (`viewTrades`, key 4)

Long page: builder, verdict (only after a deal), what they want, the finder, saved trades (only if you have some), offers (only if any exist). `#trades?give=&get=` evaluates on load.

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| Tick who you give and who you get. Both sides ticked evaluates at once | You give, You get | Top of the view. Partner is the select on You get | `data-pick` checkboxes, `#trade-team` | `/api/team` (their roster), `/api/trade` |
| Add any rostered player into the right side | Header search | Top of the view | `#find-player` | `/api/players` |
| Stop the finder trading someone | Lock icon on a picker row | Inside the row, 24×25px on a phone (Q37) | `lock` | sent as `lock` on `/api/search` (kept) |
| Pick who you cut to make the deal fit | **You drop** selects in the You give header | Only after a result. "Pick for me" is the model's cut | `data-tdrop` | `/api/trade` `{drop}` |
| Score the ticked deal | **Evaluate trade** | Under the two lists. Also runs by itself once both sides have someone | `evaluate` | `/api/trade` |
| Wipe the ticks, not the finder | **Clear** | Next to Evaluate, only when someone is ticked. Same word as the what-if banner's Clear | `clear-trade` | none |
| Put the deal in the AI GM box without sending | **Ask AI GM** | Same toolbar | `ask-gm` | none until you send |
| Reset ticks, locks and finder settings | **Reset** | Header, next to the player search | `reset-trades` | none |
| The verdict, both win %, market, package, playoff and title odds, will they say yes, category table | Result `#result` | Under the builder, after a deal | `tradeResultOdds` | `/api/trade` |
| Keep the deal to compare later | **Save trade** | On the result | `save-result` | none (this browser). Rescored later with `/api/trade` |
| Copy a pitch and log the offer | **Copy offer** | On the result. The tooltip is the only place that says it also logs the offer | `copy-offer` | `/api/offers` `{log}` |
| Ask the AI GM for a pitch and send that question | **Ask AI GM for a pitch** | On the result | `pitch` → `ask` | `/api/chat` |
| Add a throw-in or swap one player, using the finder's settings | Improve this deal | Under the result, so only after a deal | `improve` | `/api/search` |
| Your players who help this partner most | What [team] wants from you | Under the lists, once their roster has loaded | **Find deals** is `shop` | `/api/team` (`wants`) |
| Search for deals | Finder. Title is Open search, Buyers for…, Offers for…, or Complete this trade | Scroll past the lists. **Find trades** | `find` | `/api/search`, or `/api/ideas` in a points league |
| Difficulty Easy / Fair / Finesse / Hard | Finder toolbar | Fair starts on. What each means is a `title` on the button, and nothing marks the choice except `aria-pressed` (Q37) | `data-tier` | used on the next `/api/search` |
| Team, goal (win %, categories, beat a team, title), size, shape, overpay, role players only, skip injured, count my waiver moves, count theirs | Finder toolbar | Same row. Changing them clears the results with no line saying to press Find trades (Q37). Goal-category chips are `data-goalcat` | `#f-team`, `#f-goal`, `#f-vs`, `#f-size`, `#f-shape`, `#f-overpay`, `#f-outside`, `#f-healthy`, `#f-mine`, `#f-theirs` | `/api/search` |
| Sort a result column | Result headers | Click the header. The default order is not stated (Q37) | `data-sort` | none |
| Load a found deal into the builder, or save it | **Load** / **Save** on the row | In the results | `load-deal`, `save-deal` | `/api/trade` on Load |
| Compare deals you saved, on today's rosters | Saved trades | Only if you have saved one. Bottom area | `load-saved`, `unsave` | `/api/trade` each |
| Offers you copied and offers on Yahoo. Open reloads the deal on today's rosters. Mark accepted or declined. Past ones fold | Offers | Bottom. Past offers are a `<details>` summary ("N past offers") when any are still open | `offer-open`, `offer-set`, `offer-edit`, `offer-del` | `/api/offers` |

### Waivers (`viewWaivers`, key 5)

Order: header (adds left, Healthy only), Watchlist if any, Try a move, Suggested moves beside Drop candidates, Best available, Recently dropped.

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| Drop injured free agents out of suggestions, This week's streams, and the waiver moves trades are scored on | **Healthy only** | Header. Affects other views; those views don't say it's on | `#w-healthy` | `/api/state?healthy_fa=1` |
| The moves that clear the bar for the season, and title odds if Aim for is Title | Suggested moves | Third block | **Try** `mv-try` | `/api/state` (`waivers.moves`); Try calls `/api/move` |
| The healthy players you'd miss least | Drop candidates | Beside Suggested moves | **Try** `mv-try` (drop only) | `/api/state` |
| Score any add and any drop, this week and the season | Try a move `#move` | Second panel, above the suggestions. Also `#waivers?add=&drop=&day=` | `#mv-add`, `#mv-drop`, `#mv-day`, `mv-eval`, `mv-clear` | `/api/players` `{fa}`, `/api/move` |
| The best free agents, filterable | Best available | Below the grid. Filters are remembered and not announced (Q37) | `#wv-pos`, `#wv-q`, `#wv-sort` | the list is in `/api/state` until Play for is on |
| Rank those free agents on some categories only. The full-season number stays in an All column | **Play for** chips on Best available | Same toolbar. **All** clears it. A punted chip is disabled. Kept in this browser | `data-wvcat` | `/api/waivers` `{cats}` |
| Players you marked Watch, and what changed since the last pull | Watchlist | Top, only if you have any. **Unwatch**, **Try**, **Find offers** | `watch`, `mv-try`, `offers` | `/api/state` (`watch`); Unwatch is `/api/watch` |
| Players the league just dropped | Recently dropped | Bottom, only when the list is non-empty | names are `card` | `/api/state` |

### Hot & cold (`viewMovers`, key 6)

Three panels, all on the page: **Sell high** (yours, hot, priced 15% over your value), **Buy low** (other teams, cold, 15% under; **Find offers**), **Hot pickups** (free agents who raise season win %). Price is this page's price. The trade market (Mkt) is a different number; the Price tip says so, on hover. Gap and Price are coloured in opposite directions on Buy low (Q37). No actions beyond the player card and Find offers. Data is already in `/api/state` (`movers`).

### Compare (`viewCompare`, key 7)

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| Two to four players on your build: value, form, schedule, market, and your season win % with him in a roster spot | Side by side | Nav, then type a full name, or a player card's **Compare**. "Kessler" and Enter does nothing (Q37). `#compare?players=` | `#cmp-player`, `cmp-add` | `/api/compare`, `/api/players` |
| Which per-game line sits next to the z-scores | Rest of season / This season / Last 30 / 14 / 7 | On the panel. On a phone the control is wider than the screen | `cmp-line` | none (already loaded) |
| Take someone off, or clear the list | **Remove**, **Clear all** | On the chips and on each column | `cmp-remove`, `cmp-clear` | none |
| From a column: find buyers (yours) or offers (theirs) | Under the table | After two players are loaded | `shop`, `offers` | `/api/search` |

### Schedule (`viewSchedule`, key 8)

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| How many of yours play each day this week and the next three. Red = someone sits, green = an open spot | Games per day | First panel. Click a day; who starts and sits is a sentence under the grid, not a table of names | `sched-day` | `/api/schedule` |
| Each player's games per week, and how many he'd sit | Your players | Second panel. "2 −1" is games, then games lost to a full lineup; the minus is a hover title | none | `/api/schedule` |
| Which NBA teams play most, and the best free agent on each | NBA teams ahead | Third. **All games** / **On your open days**. Sort by a header. Playoff weeks are columns, not a full season | `sched-open`, `data-sort` | `/api/schedule` |
| Retry | Error panel | Only after a failure | `sched-retry` | `/api/schedule` |

### League (`viewLeague`, key 9)

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| Projected standings, weak spots, your win % against each team | Left table | First screen. Click a row | `open-team` | `/api/state`, then `/api/team` |
| That team's roster, and a trade with them | Right panel `#team-panel` | Opens for a team that isn't yours even before you click (Q37: "a panel opens below the standings without being clicked" — it is the team the page picked, the first one that isn't you) | `trade-with` | `/api/team` |
| This week, next week, a later week, the next four, or the playoffs | **Period** select | Header, right side | `#lg-period` | `/api/ahead` or `/api/playoffs` |
| Your matchup in that period, category by category | Your matchup | Under the grid, once a period is picked | `open-team` on the opponent | `/api/ahead` |
| Each playoff round, who you'd likely meet, where you're thin | Your playoff rounds | Only on the Playoffs period | `open-team` | `/api/playoffs` |
| Chance each team makes the playoffs and wins the title | Playoff race | Below. Sorted by playoff odds, not by the standings table | `open-team` | `/api/state` |
| Each finished week: the call, the result, and the model's record | Season so far | Below the race. Week 1 can be missing from the list while your record includes it (Q37) | `open-team` on an opponent | `/api/recap` |
| Every team's category odds | Category standings | Bottom | `open-team` | `/api/state` |
| Trade deadline, long weeks, playoff dates | Under the title | The next three. The rest are one hover tip ("N more") | `tip()` | `/api/state` (`dates`) |

### AI GM (`viewGM`, key 0)

| What it does | Where | How you reach it | Control | API |
|---|---|---|---|---|
| Ask in words. It may only quote `model.py` | Chat | Nav, or key 0. Four suggestion chips fill the box | `#chat-form` → `ask`; `data-sug` | `/api/chat` |
| Model, effort, web search | Header | On the view | `#gm-model`, `#gm-effort`, `#gm-web` | sent with `/api/chat` (kept) |
| Start over, or delete this conversation | Header | After a conversation exists. Delete asks the browser to confirm | `reset-chat`, `chat-delete` | `/api/chat` `{reset}`, `/api/chats` `{delete}` |
| Open an old conversation | History | Left panel. Title is cut off; the full title is a hover `title` | `chat-open` | `/api/chats` |

### Player card (any view)

Opened from a table name, the top bar, or a `nameBtn`. Closed with **Close**, another card, or a view change. Never a modal.

| What it does | How you reach it | Control | API |
|---|---|---|---|
| Per-game lines, next weeks' games, playoff-week games, market vs your build, news | The card | none | `/api/player` |
| Find buyers (yours) or offers (another team's). Runs the search and opens Trades | **Find buyers** / **Find offers** | `shop` / `offers` | `/api/search` |
| Put him on the watchlist at the top of Waivers | **Watch** / **Watching** | `watch` | `/api/watch` |
| Add him to Compare | **Compare** / **Open compare** | `cmp-add` | `/api/compare` once two are picked |
| Pretend a different line, production, minutes or health. Every tab uses it until you clear it | What if, at the bottom of the card: four selects, Apply, and Clear for this player only | `what-set`, `what-clear` | `/api/what` |

`keep` is handled in the click listener next to `skip`, but nothing on the page sets `data-act="keep"`, and `S.keep` is never created. The control that replaced it is the Streams may drop chips.

---

## 2. The jobs

### Before tip-off

Set the lineup, make today's add, check a questionable player, know if the other manager's stream is in the score.

Needs: Today's to-do and both lineups, Start / sit for today, the add plan, They won't stream, Play for if a category is close, the roster alert, a what-if if one is on. News and the live score sit beside that.

**1 view** (This week) if the roster is legal and you don't open a fold. The plan is in the Streaming adds body. Who plays later in the week is a second click inside Today. Who to drop, when you must cut someone, is a second view (My team). News is that same second view, with two folds (older items, teammates). **Folds on the path: 0 to do the job, 2 if you also want the day's players and the other paths** (day-by-day, More paths).

### A waiver run

Pick up someone for the season, or a stream for this week, and name the drop.

Needs: Suggested moves, Drop candidates, Best available (position, name, sort, Play for), Try a move, Healthy only, the watchlist, Recently dropped, and This week's plan when the add is for the matchup. Hot pickups is the same job filtered to players on a hot streak. Worth doing now repeats the top of both.

**3 views** (Waivers, This week, Hot & cold). My team is a fourth if you start from Worth doing now. **Folds: 1** (More paths, only if you want a stream that isn't the plan). The filters aren't a fold; they stay on from last time.

### A trade offer

See if a deal helps you, whether he'd take it, and get the text onto Yahoo.

Needs: the two pickers, You drop, the verdict (win %, market, package, title, will they say yes), Copy offer, the finder when you don't already have the names, Improve, Offers to reopen one, Saved trades to compare two. The names often start somewhere else: Strategy's Load, a sell-high or a buy-low, What they want, League's Trade with them, a player card.

**1 view** (Trades) once you know the names. Finding the names is a second view (Strategy, Hot & cold, League, My team or Compare). **Folds: 1** (past offers). The finder toolbar is not folded; it is a long row under a long scroll. You drop appears only after Evaluate.

### The weekly matchup

Am I winning, which categories are live, what changed if I look at one day.

Needs: the score panel (pill, win odds, score, both games-left counts, the category table and Call), They won't stream, Play for, day-by-day, Last week for what just happened. League's Period → This week is the same matchup again, with a different layout. Season so far is the record of those calls.

**1 view** (This week) for the live matchup. League is a second if you want the rest of the season or the record. **Folds: 2** (day-by-day, Last week's Show).

### Planning the season

Should I punt, who do I trade for, when are the heavy weeks, do I make the playoffs.

Needs: Strategy (the verdict and Every build), Aim for, the punt chips, My team's category odds and the Punt button, League's standings, Playoff race, Period and playoff rounds, Schedule's four weeks and playoff columns, then Trades or Waivers to act.

**4 views** before you act (Strategy, My team, League, Schedule). Trades or Waivers is a fifth. **Folds: 0.** Strategy is one long page and a 45-second wait. The trade deadline is on League, under the title, three dates showing.

---

## 3. The same number or control twice

### Win %

These are different numbers wearing the same words. On Nov 26 the testers read 56.9%, 60.5%, 61% and 61.0% as one number, and 96% next to 99% for the playoffs (`docs/Q37-findings.md`).

| Where | What it actually is |
|---|---|
| My team header sparkline, labelled Win % | The last point of `/api/recap`'s trend: your category share at each past pull. Hover reads the day. Playoff odds beside it is that same history |
| My team subtitle, "wins N% of categories" and "N% to make the playoffs" | Today's `/api/state` profile. Real odds, so a punt does not move them |
| League standings, "Win %" | The same profile, per team. This is the 61% / 99% the testers saw agreeing with the trade verdict |
| This week, "Win odds" | Chance you win **this matchup**, from the score so far and the games left. The pill calls 41–59% a Toss-up, so 59% reads as a coin flip (Q37) |
| Waivers, Try a move, "Your season win %" | Category share before → after that one move |
| Strategy, "Win % after" | Category share after that build's whole plan (adds and up to three trades), on real odds |
| A trade's "Your win %" | The punt build: punted categories count as lost. The line under it says so, in small type |
| Standings movers, on the same trade | Real odds. Q37, FT% punted: the verdict said +1.6% (55.3 → 56.9) and Standings movers said 61.0 → 60.7, −0.3, then flagged "gains more than you" |
| Compare, "Win % with him" | Your season share with him filling a spot and the other compared players you own removed. It can pick the other player from Value, Now and Your build (Q37, Kessler 61.0 vs Bam 60.8 while Bam led every other row) |

Title odds swing 2–3 points on deals whose win % barely moves, and the Accept / Decline pill does not mention them (Q37). Aim for Title swaps which of the two the pill follows; the other one sits beside it in small type.

Games left and Yahoo games left sit side by side and are often the same digits. Games left is the model's lineup. Yahoo's counts a starter whenever his team plays, even if he sits. The difference is a hover title.

### Punts

Three controls set the same list:

- Top-bar chips (`data-punt`). On every view. No sentence on the bar says the rest of the app follows.
- My team, **Punt [cats]** (`apply-punt`), for categories under 35%.
- Strategy, **Punt …** / **Stop punting** (`use-build`), for the build it just picked.

They disagree. Strategy ignores the chips while it runs, and it can say "Stay balanced" while My team is still offering **Punt TO** (Q37). After you punt, Value re-ranks and punted columns dim, including on This week, whose odds are real and do not change. My team's win %, playoff odds and Cheapest to move do not change either, and the page does not say that a punt is a concession rather than a new forecast (Q37). A trade's headline uses the punt. Standings movers, League and the My team subtitle do not.

### Play for

Two chip rows, same words, different jobs, both remembered in the browser:

- This week, under the score (`focus`). Steers lineups, streams and the plan. Win odds stay real. Cleared with **Clear** there.
- Waivers, Best available (`data-wvcat`). Re-ranks the top free agents on those categories' season odds via `/api/waivers`. **All** clears it. Nothing else on Waivers, and nothing on the other views, says it is on. Q37 arrived to Position C + Play for BLK from an earlier session: a +9.7% BLK-only cell sat under "No clear upgrades", and the drop named in the row (Podziemski) was not in Drop candidates. The row's drop is the best drop **for that pickup**; Drop candidates is the three you'd miss least overall.

### Keep, skip, and who gets cut

Four lists, easy to read as one:

| Control | Meaning | Where it shows |
|---|---|---|
| Streams may drop (`pool`) | Pressed = a stream **may** cut him. The model's three start pressed | Streaming adds. **Let the model pick** undoes your set |
| Taken (`skip`) | This free agent is out of the plan | On the stream, then as a chip |
| Use this (`moved`) | This drop is counted on every tab until Yahoo shows it | Who to drop, then the notice on every view |
| You drop (`data-tdrop`) | Who you cut for this trade only | You give, after a result |

There is no Keep button. Clicking a pressed Streams-may-drop chip is how you keep him, and the chip does not say "keep".

`S.pool` is the name of two different things. The state object sets it twice: first to the saved stream-drop list, then to `null` for the player-search list, and the second one wins, so the saved drop list does not load. The first time the top-bar search, Compare or Try a move runs, `loadPool()` fills `S.pool` with every player. `weekBody()` posts that array as `pool`, and the chips treat any non-null `S.pool` as "you picked who may be dropped." One variable, two jobs.

### Other pairs that don't match

- **Adds used.** This week: "3 made, 1 for your pending claim." Waivers: "You've used all 4 adds this week." Both true (Q37). The claim is the fourth.
- **Market and Package.** Both on every finder row, the verdict and Offers. They can point opposite ways (you overpay 13% on Market, they overpay 7% on Package). Will they say yes uses Package. Only the Package tip says so (Q37).
- **Price and Mkt.** Hot & cold's Price is that page's hot/cold price. Mkt, on the player tables and the card, is the trade price. A sell-high can be cheap on one and expensive on the other.
- **Two Clears.** The what-if notice's **Clear** is the first Clear on every view, including Trades, where the builder's **Clear** sits lower. Tester 2 wiped a what-if with no confirm and no undo (Nov 26).
- **Two standings.** League's projected standings and the Playoff race sort differently. On Nov 26 Mumbai was 4th in one and 6th in the other; Toronto flipped the other way (Q37).
- **Roster size.** My team header "13 active, 2 in IL slots" against the alert "12 players for 13 active spots" (Q37). The header counts the slot cap; the alert counts bodies in active slots.
- **Strategy's plan.** The summary can list waiver adds while the Waivers step says "No waiver move clears the bar" (Q37).
- **Drop advice against a claim.** Who to drop / the IL plan can say to cut a player your pending claim is adding (Q37, Ja Morant).

---

## 4. Hardest to find

Ranked by a dated complaint or a tester who could not do the thing, then by clicks from a fresh load. Q36 (Nov 24) put Strategy in the nav; the pages themselves were not rebuilt.

1. **Who plays on a given day.** Martin, Nov 28, could not find it (ROADMAP). It is This week → Today → **The week day by day** → the day row, and the row then shows both sides. Q37, the same week: the toggle "looks like a plain bold label, not a button." **2 clicks**, both on the first panel, the first of them not looking like a control. The fold is forgotten on reload.

2. **The opponent won't stream.** Martin, Nov 28 (ROADMAP; the code comment quotes "cant i select whether they stream or not"). The switch is a ghost button, **They won't stream**, inside a muted sentence in the score panel, and the sentence only exists when the model is adding someone. **0 clicks, one scroll** past Today. On a phone the score starts around 720px down (Q37).

3. **Streams if the claim fails.** Martin, Nov 25: "so hard to find" (ROADMAP, Q38). **Show streams without the claim** is a primary button inside the "No adds left" box, and only when a pending claim is using the last add. The quieter **Ignore the claim** line is a different place, and it is hidden in that empty state. **0 clicks** if you are already on This week, then a scroll to the fourth panel, then knowing the empty box is the control.

4. **What to do, and the reminders.** Martin, Nov 25: "is there no section telling me tips or what i should do … or reminders?" (ROADMAP, Q37). The pieces exist and are not together. Today's to-do is This week. Season adds and sell-highs are My team → Worth doing now. A claim's submit-by is a tag on a stream row. The trade deadline is League, under the title, with everything past the next three dates behind a hover. **3 views** for one job, and no view is called reminders.

5. **An offer after it was rejected, and the detail on it.** Martin, Nov 25: "how do i see more advanced details on those? and … when a trade gets rejected … why is it still there?" (ROADMAP). Open offers are the last panel on Trades. Rejected ones are inside **N past offers**, a `<details>` fold. **Open** is a ghost button on the row, and after it loads, the verdict looks like any deal you just built (Q37). **1 click** (Trades) **plus a scroll past the builder, the finder and saved trades, plus 1 to open the fold, plus 1 for Open.**

6. **Who to drop, as a choice.** Martin, Nov 24: "doesnt it make more sense to be able to pick who to drop rather than who not to drop" (ROADMAP, Q37). The full table (this week, next week, the season) is on My team only while the roster check says you must cut someone. Otherwise the only control is **Streams may drop**: every healthy player as a chip, three pressed, no legend, and pressed means "you may cut him" (Q37 tester 1). **1 click** from the alert's **Who to drop** when the alert exists. When it doesn't, the table is not on the page.

7. **Waivers filtered from last time.** Q37 tester 1, Nov 26: Best available opened on Position C and Play for BLK, ranking a 0.0% season add at +9.7% in the BLK column, under the heading "No clear upgrades." No "Filtered" line and no reset. The controls sit on Best available, below Try a move and the suggestions grid. **1 click** (Waivers), then a scroll, then knowing **All** and **Any** are the off switches.

8. **The trade finder, and which difficulty is on.** Q37 tester 2: changing the partner or the punt wiped the results with no "press Find trades," and Easy / Fair / Finesse / Hard are hover text, with Fair on and only `aria-pressed` showing it. The finder is below both rosters. **1 click** (Trades), then a scroll. Count my waiver moves and Count theirs are checkboxes in that same row; they change every trade number, not just the search.

9. **What a column means.** Q37 testers 1 and 3: Wk, PO, GP, Plays, Value, Now, Mkt and Trending explain themselves only on hover, and Now's green/red is "against Value," so Jokić reads red. Martin, Nov 7, had already said the native tooltip was too slow to notice (DESIGN.md, Instant tips). The instant tip is still hover-only. **0 clicks, and no way to learn the column without pointing at it.** This is on every player table.

10. **Compare, and which row is the answer.** Q37 tester 2: typing a surname and pressing Enter does nothing (the field wants the full name), and "Win % with him" picked Kessler while Value, Now, the last 14 days and Your build all picked Bam, with no line saying why. **1 click** to Compare, then an exact name, twice. Or a player card (**click the name, then Compare**) and you still need a second player before anything scores.

Two that are no longer hard to find, so they stay out of the ten: Strategy (Martin, Nov 24, HISTORY: "where tf is strategy … it's a little bit hard to navigate or find things at times"; it is key 3 now), and the per-player win % on the trade pickers (Martin, Nov 7, tried and removed the same day; the deal is the comparison). The nav complaint is not gone. Nov 28 is the same sentence again, about the pages behind the nav.
