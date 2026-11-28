# Q37 findings (Nov 26, 2026): three usability testers on the running app

Backlog for Q37 (correctness) and Q37b (visual / phone). Tester 1: a manager's normal week. Tester 2: trades. Tester 3: visuals and accessibility.

---

# Q37 usability test, tester 1 (Nov 26, 2026, desktop 1440x900 + phone 390 iframe)

Persona: a fantasy manager who knows 9-cat H2H well and has never seen the app. Only the page was used, no source code. State found on arrival: a what-if "LaMelo Ball out until Nov 30" was already active (I left it alone). Waivers' Best available came up pre-filtered to Position C + Play for BLK (left over from an earlier session); I reset it to Any / All. I punted TO and then un-punted it, and cleared the one Try-a-move I evaluated. Console: only a favicon.ico 404.

Loose timing: landing and reading This week took ~3 min; Waivers best pickup + drop ~4 min; My team + punt ~3 min; Strategy cost 45 s just waiting; Hot & cold ~1 min.

## Landing / global
- annoying | working out what to do first | the top of the page is two stacked banners (yellow "What if: LaMelo Ball out until Nov 30…" plus a white box about the IL slot and "12 players for 13 active spots") before the matchup | I expected the matchup verdict first, with the roster fix as one short action line | top of This week
- annoying | knowing whose what-if this is | "Every number in the app is on this until you clear it" with nothing saying who set it or when. A new user can't tell whether it's real news or a test | yellow What if bar
- annoying | understanding the IL message | the same advice is said twice on one screen: in the banner ("Move him to the IL slot…") and again inside the matchup card ("This counts LaMelo Ball in an IL slot…") | expected it once | banner + matchup card
- polish | knowing what the header controls do | "Aim for Season / Title" and the "Punt" chip row in the top bar have no explanation in place, and nothing says they change every tab | top bar
- polish | finding the data freshness | the sidebar freshness list (Stats, Box scores, …, 9 rows) is useful but dense; "News 3h ago" was the only amber row and I didn't know whether to act | sidebar footer
- polish | favicon | favicon.ico 404 in the console | browser tab

## This week
- annoying | "am I winning?" | the pill says "Toss-up" next to "Win odds 59%" and "Expected score 4.7–4.3". 59% reads as a slight edge, not a coin flip | expected "Slight edge" or the cutoff explained | matchup card, top left
- annoying | reading the games count | "Games left 24 vs 23" and "Yahoo games left 24 vs 23" sit side by side with identical numbers and no hint how they differ | show the second only when it differs, or explain it | matchup card stats row
- polish | close categories | Call labels use odd thresholds: PTS 62% = "Chase" but AST 69% = "Ahead"; BLK 60% is "Chase". The tooltip explains (65%+), but "Chase" for a category you're ahead in reads like you're behind | e.g. "Lean" or "Hold" | Call column
- polish | games played so far | "Games played so far: 20 vs 22" is buried at the end of the "Chase PTS, BLK…" sentence | put it beside Games left | under the category table
- polish | day by day | "The week day by day" looks like a plain bold label, not a button; I almost didn't click it | add a chevron/affordance | Today card, right side
- polish | day by day | the Win column shows "44% -4.6" and "59% +15.0": the unit of the delta (points of win %) isn't stated, and it says "A big drop in Win marks a day to stream for" while elsewhere I have no adds left this week | day-by-day table
- polish | start/sit | "Plays 94%" and "Boost +0.4 min while Jimmy Butler III, Stephen Curry and Kristaps Porziņģis are out (long-term and medium-term)" are long and cryptic; "-2.3% sit him" doesn't say of what (win odds) | Start / sit table
- annoying | streaming | "Streams may drop:" chip row has 12 player chips, 3 of them pressed (Kuzma, Suggs, Black) with no legend; "Anthony Black −0.6" has an unexplained number | expected "tap to allow as a drop" text | Streaming adds
- polish | adds used | This week says "You've made 3; your pending claim for Ja Morant uses the rest" while Waivers says "You've used all 4 adds this week". Both are true, but they read like different counts | use one phrasing | Streaming adds vs Waivers intro

## This week, phone (390 px)
- annoying | seeing my odds on a phone | the category table is 480 px inside a 356 px card, so "Your odds" and "Call", the two columns that matter, are scrolled off to the right with no scroll hint | drop or stack the You/Opp columns on narrow screens, keep odds + call visible | category table
- annoying | getting to the matchup | sticky header (~160 px) + What-if bar + IL banner push the matchup card to ~720 px, so the score and win odds are below the fold | collapse the banners on phone | top of page
- polish | top nav and punt chips scroll sideways with no fade/arrow; the punt chips stop at "3PM" | header
- polish | tap targets are 20–23 px tall (punt chips, Play for chips, day buttons "Fri, Nov 27", drop chips) | aim for ~40 px on touch | throughout

## Waivers
- annoying | finding the best pickup | Best available came up filtered to Position C + Play for BLK from an earlier session, ranking Daniel Gafford "+9.7% for Brandin Podziemski" while "No clear upgrades" sits right above. I first read Gafford as a 9.7% upgrade; his All column was 0.0% | don't persist these filters silently, or show "Filtered: C, BLK · reset" | Best available
- annoying | who to drop | Best available rows say "for Brandin Podziemski" (the best drop), but Drop candidates lists Kuzma, Suggs, Black and not Podziemski | explain that the drop is per pickup, or make them agree | Best available vs Drop candidates
- annoying | reading the tables | Drop candidates, Best available, Recently dropped and the move result all overflow at 1440 px wide (Mkt, REB…TO cut off, "claim by N…" truncated) | fit or drop columns on a desktop width | all Waivers tables
- annoying | jargon | Wk, PO, GP, Plays, Value, Now, Mkt explain themselves only on hover (dotted underline). "Mkt 0 #236" and "Trending 53% +4 · starts 39%" stay cryptic even then | short inline legend | table headers
- annoying | hot/cold colours on one row | Kyle Kuzma has a red down arrow ("Running cold") on Value -4.84 but a green Now -4.66 (= "hot start" against Value). Two opposite signals on one row | Drop candidates, Kuzma row
- annoying | evaluating a move | the result pill says "Toss-up" while showing season win "-0.1% 60.5% → 60.4%", playoff odds -0.3% and title odds +1.3%. No one-line verdict (do it / don't); "Toss-up" reads like a matchup word | move result
- polish | evaluating a move | the per-category table has an unlabeled delta column, and "This week" is all dashes (because there are no adds left) | hide the column when empty | move result
- polish | "Try" buttons look like grey text, not buttons | Drop candidates / Best available rows
- polish | the column titled "Add" holds timing ("claim by Nov 27", "now") | rename "Available" | Best available
- polish | numbers shift between tables: Anthony Black Mkt "5 #101" in Drop candidates vs "5 #97" in the move result a minute later; Gafford "#128" vs "#124" (a Yahoo sync happened in between, but nothing told me) | Waivers
- polish | injury tip on Jalen Williams says "ruled out for Monday's game against the Pacers" while the tag says "O · back Mar 2" | stale news text vs return date | Best available
- polish | boost tags "+1.4 min while Ja Morant +1 is out": "+1" (one more teammate) is unclear | Robert Williams III row
- ok | finding a player by name | both the Name filter ("gafford") and the top "Find a player" box (full name + Enter opens a clean player card) worked. The nickname "wemby" finds nothing (fine)

## My team
- blocker | understanding how good my team is | four different "win" numbers: header sparkline "Win % 56.9%", subtitle "wins 61% of categories", Waivers "Your season win % 60.5%", Strategy "61.0%". Also "Playoff odds 96%" in the sparkline next to "99% to make the playoffs" in the subtitle, on the same line | one number, one name, or label each so the difference is obvious | My team header
- annoying | roster size | header says "13 active, 2 in IL slots" while the banner says "You have 12 players for 13 active spots" | My team header vs banner
- annoying | the advice at the bottom | "When Ja Morant (back Dec 1) and Cameron Boozer (back Dec 21) are back, cut Kyle Kuzma and Ja Morant", while Ja Morant is my pending claim ("claim pending · clears Nov 28"). Why claim someone the app says to cut? | under Roster
- annoying | roster table | at 1440 px the z-score columns are cut after 3PM; PTS…TO need a sideways scroll | Roster
- annoying | what a punt does | punting TO dims the TO tile and re-ranks Value (Jokić 10.55 → 12.52), but Win %, "wins 61%", playoff odds and "Cheapest to move" don't change, and nothing on the page says what a punt means. I couldn't tell whether the punt helped | show "with this punt: X% vs Y%" or a one-line explainer | My team after Punt TO
- annoying | contradictory punt advice | My team offers a "Punt TO" button (TO rank 12/12), but Strategy says "Stay balanced: no punt beats it", then "For the title: punt FG% + FT%" | Category odds card vs Strategy verdict
- polish | "Cheapest to move: BLK +5.0%…" is jargon | Category odds card
- polish | "Sell high on Cameron Boozer" while he's out until Dec 21, 5 GP. Selling an injured player is a tough pitch; the card's red note on Hot & cold explains it, this one doesn't | Worth doing now
- polish | on the full-page view the sidebar's background stops partway down | layout

## Strategy (reached via "Should you punt?")
- annoying | getting a punt answer | "Comparing builds… about 45 seconds" with a spinner and no partial result. I waited ~45 s | cache the last result, or show it at once and refresh after | Verdict
- polish | the plan says "2 waiver adds and 3 trades" when I have no adds left this week, and its Waivers step says "No waiver move clears the bar" while the plan lists "add Grayson Allen", "add Peyton Watson" | Plan table

## Hot & cold
- annoying | spotting buy-lows | Buy low shows Gap and Price in red ("-87% #133"), but a cheap price is good for me as a buyer. Red reads as bad | colour by "good for you" | Buy low table
- polish | only one sell-high (Cameron Boozer), and he's injured ("Out until Dec 21: his run came before it"), so the section offers nothing actionable | Sell high
- polish | Price vs Mkt: two market-ish columns side by side, unclear difference | header
- polish | tables overflow at 1440 px (TO cut in Sell high; Now cut in Buy low) | both tables

## Top 5 to fix
1. One win number. My team shows Win % 56.9%, "wins 61% of categories", playoff odds 96% next to "99% to make the playoffs"; Waivers says 60.5%, Strategy 61.0%. Pick one name per number and make the header and subtitle agree.
2. On a phone, This week hides "Your odds" and "Call" off the right of the category table, and the banners push the matchup below the fold. Keep odds + call visible at 390 px and collapse the banners.
3. Punting gives no feedback: the punt toggle re-ranks values but shows no change in win/playoff odds and has no explanation, and "Punt TO" on My team contradicts Strategy's "Stay balanced". Show what the punt does to your odds and line up the advice.
4. Waivers filters persist silently (C + BLK on arrival), so a +9.7% BLK-only pickup sits under "No clear upgrades" and suggests a drop (Podziemski) that isn't in Drop candidates. Show and reset active filters, and explain the per-pickup drop.
5. Wide tables overflow even at 1440 px (Roster, Drop candidates, Best available, Hot & cold), and the key headers (Wk/PO/Plays/Value/Now/Mkt/Trending) work only on hover. Trim columns and add a short legend. Also give the move result a one-line verdict instead of "Toss-up".

---

# Q37 usability test, tester 2 (trades, offers, compare, league, schedule)

Desktop 1440x900, headless Edge. One accident: I clicked the what-if banner's "Clear" when I meant the trade's Clear, which wiped the owner's what-if (LaMelo Ball out until Nov 30). I put it back through his player card (Health: Out until 2026-11-30, Apply). `data/whatif.json` now reads `{"LaMelo Ball": {"health": "out", "until": "2026-11-30"}}`. Punt, finder settings and trade picks are all back to their defaults (Reset).

## Global
- blocker: wanted to clear my trade picks, but clicked the first "Clear" on the page, which is the what-if banner's ("What if: LaMelo Ball out until Nov 30 ... Clear"). It deleted the what-if at once, with no confirm and no undo. Expected a distinct label like "Clear what-if" and a confirm or undo. Where: banner at the top of every tab, sitting above the trade builder's "Clear".
- annoying (confirming the other tester): My team says "wins 61% of categories · 99% to make the playoffs", and right under that, on the same card, "Win % 56.9%" and "Playoff odds 96%". The playoff odds also disagree (96% vs 99%), which is new. League and the trade verdict use 61% / 99%. Where: My team, the "fatty zhou / Projected 1st of 12" card.
- polish: favicon.ico returns 404 (console error).

## Trades: finder
- annoying: changing the partner or the punt wipes the results without a word. Nothing says "settings changed, press Find trades". I wasn't sure the search had even run. Where: "Open search", Team select, header Punt chips.
- annoying: the results aren't sorted by "You". Row 1 is +0.8% while row 8 (Kerala, LaMelo/Boozer/Black for Jerome/Clingan/Bassey) is +1.1%. The sort order is never stated and the headers can't be clicked. Where: results table under "Count their waiver moves".
- annoying: Market and Package often point opposite ways. Luka trade: "Market: You overpay 13% (111 → 97)", "Package: They overpay 7% (89 → 96)". Who's winning on value? Expected one value verdict, or a line saying which one "Will they say yes" uses (only the Package tooltip says so). Where: finder rows and the trade verdict.
- annoying: the Market "%" isn't the plain change. "66 → 135 +51%" and "12 → 64 +81%" are shares of the bigger side (the tooltip says so), so they read as wrong numbers. Where: Market / Package columns in the finder and in Offers.
- polish: many near-duplicate rows that differ only by a throw-in nobody wants (Obi Toppin / Charles Bassey / Aday Mara as the third player). Where: punt FT% results for Kerala blasters.
- polish: Easy / Fair / Finesse / Hard are explained only in hover text, and nothing says which one is on (Fair is on by default; only aria-pressed shows it).
- polish: the "What X wants from you" table and the roster tables have no tooltips on Wk, PO, GP, Plays, Now, Mkt ("100 #1"). PO turns out to be playoff-week games, but only the per-cell hover says so.

## Trades: verdict (hand-built and loaded deals)
- blocker: under a punt, the verdict and the Standings movers contradict each other. Luka deal with FT% punted: verdict "Your win % · FT% counted as lost +1.6% 55.3% → 56.9%", but Standings movers says "fatty zhou you 61.0% → 60.7% -0.3%". "7 things to check" then flags "John Ball gains more than you (-0.2% vs -0.3%)". Every Head-to-head row is positive. I can't tell whether this trade helps me. Where: Trades > verdict, "Standings movers", "things to check".
- blocker: the verdict pill disagrees with title odds and doesn't mention them. Kessler for Bam: "Decline", win % -0.2%, but "Title odds +2.8% 27% → 30%". Luka deal: "Accept" with "Title odds -2.5% 29% → 26%". Title odds move 2–3 points on deals that barely move win % (Ingram for Giddey/Nurkić: +0.2% win, +2.9% title), so they look like simulation noise. Expected a stable number, or a note on how much it wobbles, and the verdict to explain itself when the two disagree. Where: verdict box, "Title odds".
- annoying: the "Accept" / "Decline" / "Toss-Up" pill has no explanation and reads like a button. "Accept" on a deal I'm about to propose: accept what? It sits next to "Will they say yes: Maybe". Expected "Send it" / "Don't send" with a one-line reason. Where: top-left of the verdict box.
- annoying: "gains more than you" is used when both teams lose ("-0.2% vs -0.3%"). Where: Standings movers flags and "things to check".
- annoying: precision mismatch. Header shows "+1.0% 61% → 62.1%", Standings movers shows "61.0% → 62.1% +1.1%" for the same deal. Playoff odds "+0.5% 99% → 99%" shows a change on equal numbers. Where: verdict and Standings movers.
- annoying: the roster-move sentence is hard to follow and sometimes cuts a player the deal just brought in: "after this deal Kyle Kuzma, Aday Mara and Ja Morant" (Mara comes in this trade; Morant is my pending waiver claim). Also "You pick up Kevin Porter Jr., Daniel Gafford with the open spot" (two players, one spot), then Gafford is cut later. "Kerala blasters picks up Kevin Porter Jr.." has a double period. Where: paragraph under the category table, starting "Win % = share of categories...".
- annoying: in a 3-for-3 with Wesburn, they "pick up Kevin Porter Jr., Daniel Gafford" and I drop Kuzma. Nothing says why an even swap needs roster moves (my pending Morant claim? their open spots?).
- annoying: "On this season's hot and cold starts alone it looks bad to them (-7.99)": unknown units, and it's unclear whether it changes "Will they say yes". Where: same paragraph.
- annoying: "After this you'd win TO under 35% of weeks: worth thinking about punting it" shows on every deal, even with FT% punted and TO at 21% before the trade. It's noise, not trade-specific.
- annoying: "Copy offer" also "logs it under Offers sent" (tooltip only). A copy button that quietly records an offer as sent is surprising; I didn't press it.
- polish: player name cells run labels together ("LaMelo Ballwhat ifO · back Nov 30+3.8 min while Anthony Edwards +1 is out, until about Dec 21 PG"). "+1" is never explained.

## Trades: saved trades and Offers
- annoying: Saved trades lists deals with "Ball Don't Lie" and "Point God", which aren't teams in this league, and "Not on your roster: Jayson Tatum...". They look like leftovers from another league or season. Expected them hidden or auto-archived. Where: "Saved trades".
- annoying: no sent/received split. Offers other teams made me ("They offered it, gone from Yahoo") sit in the same table under a "Sent" date column, and You give / You get doesn't say who proposed. Where: "15 past offers".
- annoying: offers they sent me get "Predicted: Long shot" in red. John Ball offered Giddey + Nurkić for my Ingram, and the app predicts a long shot that they'd accept their own offer. Opening it again says "Will they say yes: Long shot". Where: past offers row, then the verdict after "Open".
- annoying: after "Open" on an offer, nothing says it's the Nov 25 offer to Umbrella Corp. It looks like any hand-built trade, and the numbers changed (offers row 66 → 135 vs verdict 69 → 137) with no "values moved since you sent it" note. Where: verdict box after Offers > Open.
- polish: "Remove" on offers and saved trades has no tooltip. Can it be undone? (Not tested.)

## Compare
- annoying: there's no "who's better for me" line. Kessler vs Bam: Bam is ahead on Value (2.21 vs 1.77), Now, Last 14 days (5.67 vs -2.78), "Your build 61 #17 vs 32 #38", and "one to buy". But "Win % with him" is Kessler 61.0% vs Bam 60.8% -0.2%. The headline metric picks the opposite player and nothing explains why, or which roster spot "with him" uses. Where: Compare > "Side by side", first row.
- annoying: "Nov 30–Dec 13: 2 / 3" games over a 14-day week looks like a bug until you find the Schedule grid (a long gap with no games, the NBA Cup break I think). Nothing says why. Where: Compare > "NBA games".
- polish: "GP / MIN — / 30.6": the dash for GP is unexplained. Picking a player only works by typing an exact full name into a datalist; typing "Kessler" and pressing Enter does nothing.

## League
- annoying: two standings orders on one page. "Projected standings" has Mumbai 4th (53%) and Toronto 5th, while "Playoff race" has Toronto 4th (95–85) and Mumbai 6th. Where: League table vs "Playoff race".
- annoying: "Season so far" lists weeks 2–5 only. Week 1 is missing, though my record (26–19–0) covers 5 weeks. Where: "Season so far".
- polish: title and playoff odds are easy to find (Playoff race: 99% / 27%), but "Favourite at 50–60%: 3.5 of 6 (3.2)" doesn't say the bracket number is the expected count.
- polish: a "John Ball / Weak in TO / Trade with them" panel opens below the standings without being clicked.

## Schedule
- annoying: Week 7 is a 14-day week split over two grid rows, and the second row has no label. Most of it shows "— no games" with no reason (Cup break?). Where: "Games per day", rows under "Nov 30–Dec 13 Week 7".
- annoying: "most games" covers only the next 4 weeks plus playoff weeks 21–23. There's no full-season view of the heaviest weeks. Week names flip between "Wk 21" and "Playoffs (Mar 22–Apr 11)" on League. Where: "NBA teams ahead".
- polish: "2 −1", "4 −1", "3 −2" in Your players (Suggs, Black, Kuzma) are unexplained. Games lost to a full lineup? Where: "Your players" table.
- polish: "Best free agent Kevin Huerter -3.15": a negative value with no scale.
- annoying (confirming): the wide "Your players" table is cut off (1753px table in a 1174px box, scroll hidden at the bottom).

## Top 5 to fix
1. Punt verdict vs Standings movers contradiction (+1.6% vs -0.3% on the same deal), plus "gains more than you" on losses. I couldn't tell whether a punt trade helps me.
2. The what-if banner's "Clear" deletes a what-if with one click, no confirm, no undo, and shares its label with the trade "Clear" just below it.
3. The verdict pill (Accept / Decline / Toss-Up) has no reason and ignores title odds, which swing 2–3 points on near-zero deals. Rename it ("Send it" / "Don't send"), give a one-line reason, and say how noisy title odds are.
4. Offers: separate received from sent, and drop "Predicted: Long shot" for offers the other team made. Show which offer is loaded after "Open", and flag value changes since it was sent.
5. Value signals that disagree with no summary line: Market vs Package pointing opposite ways in Trades, Compare's "Win % with him" against every other row, and My team's 61% / 99% vs 56.9% / 96% on one card.

---

# Q37 tester 3: visual / accessibility pass (Nov 26, ~20:02–20:15 UTC)

How I checked: headless Edge through the Playwright MCP. Desktop was 1440x900. Phone was a 390x844 iframe; I hosted it on a localhost 404 page because Edge refuses an iframe written into about:blank (chrome-error). Screenshots weren't used. Everything comes from computed styles: oklch was converted to sRGB with a canvas, and WCAG ratios were computed with each element's opacity chain applied. Afterwards I put things back: punts are `[]` again, and I didn't touch the what-if, the chat send box, or any Clear/Remove button.

## Global (top bar, every tab)
- blocker: **This week failed to load** for about 3 minutes, right after "Yahoo synced 1 min ago" (around 20:05). The card showed `Couldn't load this week: normalize() argument 2 must be str, not dict. Try again` and `/api/week` returned HTTP 500 six times, including after a full reload and with no punts set. It recovered on its own by about 20:12. Clicking punts did not cause it: it failed with FT%, with TO, with both and with none. The raw Python error is also shown to the user.
- annoying: on phone the **sticky header is 161px of an 844px screen (19%)** on every tab (`header.top` sticky, top 0).
- annoying: on phone the **nav row is 1107px wide in 390px** and the **punt chips are 643px wide in 358px**. Both scroll sideways, but neither has a fade or an arrow (mask none). BLK and TO are off-screen, so you can't tell they exist.
- annoying: **tap targets on phone**: nav buttons 34px tall; punt chips 23px (FG% 48x23); Season/Title 21px; Refresh 33x29; the what-if notice's Clear 23px; the opponent `select.me` in the top bar is only **17px** tall; player-name buttons (`rowbtn`) are 15–20px.
- polish: the punted chip shows dark-filled plus line-through, so its state doesn't depend on colour (good). The chips have no `aria-pressed`, though (reads `false` on every chip, punted or not).
- polish: **focus ring is visible**: a 2px solid accent outline on every control I tabbed through, using :focus-visible. There's no skip link, so it takes 22 Tabs to get past the nav, opponent select, search, Season/Title and the 9 punt chips. Keys 1–9 and 0 switch views correctly (1 This week … 9 League, 0 AI GM). Quirk: the first Tab after load landed on "My team" (the current tab), not "This week".
- polish: **minus signs are mixed**: hyphen in values (`-3.61`, `-2.3%`, `-1.69`), U+2212 in Trending (`−4`) and Price (`−87%`). Plus signs show on deltas (`+0.2%`, `+6.45`) but not on Value or Now.
- polish: **11px text** in every status tag (`Behind`, `Ahead`, `O · back Nov 30`, `claim by Nov 27`, `+1.7 min while Ja Morant…`).
- ok: base text contrast passes everywhere I measured. With no punt set, nothing fails AA on any tab except disabled primary buttons at opacity 0.5 (2.7:1, `Evaluate trade` / `Evaluate move` / `Comparing…`), and WCAG exempts disabled controls. Number cells are right-aligned and use tabular-nums.

## Punt dimming (FT% + TO, then undone)
- ok: dimming is consistent. The th and every td dim to opacity 0.3 (`punted-col`) in every player table: My team (15/15 rows), Strategy's two buy/sell tables, the Trades roster, Waivers (all three tables), both Hot & cold tables, the Schedule player table, League (roster and the category table), the Compare rows and This week's category rows (FT% and TO rows dim). On My team the category cards dim to 0.38.
- polish: Strategy's build picker (`row.pick` buttons FG% / FT% / TO) doesn't dim. It's a control, so that's probably intended.
- annoying: **punted text falls to 1.55–2.35:1**: `FT%` header 1.55:1 (muted grey at 0.3), a punted value `0.6` 1.92:1, the My team card `59%` (20px) 2.35:1 and `rank 2 / 12` 1.77:1. The dimming is deliberate, but at 0.3 opacity those numbers are barely readable. Opacity 0.45–0.5 would keep about 3:1.
- polish: This week dims FT% even though This week uses real odds. In this matchup FT% is an 87% win you'd dim out of sight.

## This week
- annoying (phone): the category table (`Category | You | Toronto blue jays | Your odds | Call`) is 480px in a 356px wrapper, and the lineup tables are 491px and 1006px. They have the right-edge fade, but no sticky first column.
- polish: the category rows carry a red/green dot next to each odds %, with Behind/Ahead/Chase tags in text, so colour isn't the only signal. Fine.
- polish: lineup `-2.3% sit him` is red, which correctly means bad for me.
- polish (phone): day rows are 33px and their day buttons (`Fri, Nov 27`) 20px.

## My team
- annoying: **the colour in the "Now" column is relative to Value and nothing explains it**. `Nikola Jokić Now 10.23` is red because it's below his Value of 10.55, so the league's best player reads red. `-4.66` reads green elsewhere (Waivers). There's no legend; the only explanation is a hover tooltip on the cell.
- annoying: the Wk/PO game counts are coloured too (`Wk 0` red, `PO 12` green) with no legend, and colour is the only signal.
- polish: the "Value" cell uses an inline SVG trend with pos/neg colour, so `1.77` red sits next to `-0.20` red. Same relative-colour issue.
- annoying: the roster table is 1431px in a 1174px card on desktop, and 1431 in 356 on phone. The fade cue is there, but there's no sticky player column, so after scrolling the stat columns lose the name. Sticky `th` doesn't work because `.tw` is `overflow:auto` with no max-height, so the header row scrolls away on long tables.
- polish (phone): 91 player-name buttons at 15px tall.

## Strategy
- ok: no contrast failures. It wasn't run during my pass (it shows "Compare builds"). Earlier in the session another session's "Comparing…" ran with the button disabled at 2.7:1, which is exempt.

## Trades
- annoying (phone): **the roster checkboxes are 13x13px** (33 of them) and the **Lock buttons 24x25px** (30). Those are the main actions on this tab. The small ghost buttons are 20px tall (40 of them) and `Find deals` is 22px.
- polish: the "Long shot" pill is red. Is a long-shot offer "bad for me"? It reads as a warning; OK.
- annoying: the tables are 1555px in 1174 (desktop) and 1555/1082/1142px in 356 (phone).

## Waivers
- annoying: Trending colours **`63% −4` red and `53% +4` green**, the roster% change, whatever the player is worth to you. That's ownership momentum, not good or bad for me.
- annoying: the Now column has the same relative-colour issue as My team (`-4.66` green, `1.42` red).
- annoying: the tables are 1883px and 1695px in 1174 on desktop; the 1883px table is the widest in the app.
- polish (phone): 18 `Try` buttons at 48x22; the "on" checkbox is 13x13.

## Hot & cold
- annoying: **Buy low colours its two cells in opposite directions**: `Gap -3.61` is red (he's running cold), while `Price −87%` is green (cheap for you). The same row says bad and good at once. Sell high is green on both (`+6.45`, `+42%`).
- annoying: tables are 1196px and 1705px in 1174 (desktop).

## Compare
- polish (phone): the segment control (`Rest of season / This season / …`) is 548px in 322px and scrolls, and its buttons are 32px tall. The `Remove` x buttons are 23px tall (I didn't click them).
- polish (phone): the sticky player header cells are 98px tall.

## Schedule
- polish: **11px table headers** (`Week`, `Mon`, `Starts`) and 11px `no games` labels (32 of them).
- annoying (phone): day buttons are 19–25 x 26px (32 of them) and sort headers 17px tall.
- polish: `Open 6` green and `Sit 2` red use colour only. Fine as a reading of good and bad, but it has no legend.
- annoying: tables are 1753px (desktop and phone) and 1072px (phone).

## League
- polish: **10.4px rank numbers** in the category table (108 cells, e.g. `44% 8`), muted grey. That's the smallest text in the app.
- polish (phone): 34 clickable standings rows at 33px, and team-name buttons at 20px (54 of them).
- annoying: the roster table is 1302px in 734px (desktop).

## AI GM
- polish: the history title (`span.hist-t`) is clipped at 210px of 505px (ellipsis, overflow hidden). That's fine if a full title shows on hover.
- polish (phone): the model and effort selects are 31px; the checkbox is 13x13.

## Top 5 to fix
1. **This week 500s after a Yahoo sync** (`normalize() argument 2 must be str, not dict`, about 3 minutes, raw Python error shown to the user). The model/server side needs a guard, and the UI should show a plain message.
2. **Colour on Now / Value / Wk / PO / Trending isn't "good or bad for me"**: Jokić's `10.23` is red, `-4.66` is green, and Trending's `−4` is red. Each needs a legend or visible text, or should drop the colour. Hot & cold Buy low also gives one row a red Gap and a green Price.
3. **Phone tap targets**: Trades checkboxes 13x13 and Lock 24x25, punt chips 23px, the top-bar opponent select 17px, Season/Title 21px, player buttons 15–20px.
4. **Phone chrome**: the 161px sticky header (19% of the screen), and the nav (1107px) and punt row (643px) scroll sideways with no cue. BLK and TO are hidden.
5. **Wide tables**: 1196–1883px tables (1431 in a 356 phone wrapper) have the fade cue but no sticky player column, and sticky `th` never sticks inside `overflow:auto`. Punted columns at 0.3 opacity also drop to 1.55–2.35:1; 0.45–0.5 would keep them readable.
