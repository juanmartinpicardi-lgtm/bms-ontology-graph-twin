# Niagara test pack (D8, steps 1 to 4)

For a colleague with Niagara Workbench (4.10 or later), on their own machine. About 45 minutes. Follow
`CHECKLIST.md`, write the outcome in `RESULTS.md`, and put screenshots and the station diff in `returned/`.
Nothing here needs our app: every file opens in Workbench on its own.

| File (in `files/`) | What it is |
|---|---|
| `troop_d_station.bog` | Step 2: a new station skeleton from Troop D's confirmed I/O plan: 722 points, 68 equipment folders, 67 controllers on 3 MS/TP trunks, 434 histories, 124 alarms, 5,194 tags |
| `troop_d_tags.csv` | Step 1: every equipment folder and point with its Haystack tags and Brick class; the 126 points still proposed are listed with status `proposed` and no slot path (they are not in the station) |
| `troop_d_points.csv` | Where each point went: controller, trunk, BACnet object, history and alarm, and the rule that placed them |
| `troop_d_folder_counts.csv` | Points, histories and alarms per equipment folder (checklist point 4) |
| `checks.json` | Our own checks, run without Workbench: unzips and parses, only types Niagara ships, every point and tag present, reads back as the same graph |
| `writeback_owner_station_original.bog` / `_tagged_copy.bog` / `_diff.csv` | Write-back test on a stand-in owner station (built from Troop D's BMS export, no tags): the original, the copy after the tags were written, and the diff that was confirmed |
| `writeback_nhaystack_simple_original.bog` / `_tagged_copy.bog` / `_diff.csv` | The same on a real Niagara 4 station (the nhaystack test station, data/raw/SOURCES.md) |
| `troop_d_logic.bog` | Step 3: the station skeleton plus a `Logic` folder: 1,338 kitControl blocks and 1,924 links for 58 units, made from Troop D's sequences of operation. Each block carries the sequence statement it came from in its `pm:cite` tag |
| `troop_d_logic_map.json` / `_logic_blocks.csv` | Every block, the facts it rests on, their source and citation (file, page, section); the inputs left open and why |
| `troop_d_graphics.zip` | Step 4: one Px graphic (`px/`) and one HTML5 page (`html/`) per unit, 68 units, 722 bound points, each value bound to the point's ord in the station; `index.html` lists them |
| `nhaystack_simple_logic.bog` / `_logic_map.json` / `_logic_blocks.csv` / `_graphics.zip` | Steps 3 and 4 on the real Niagara 4 station: 23 blocks for its AHU from the library defaults (it has no sequence), graphics for 4 folders |
| `steps34_checks.json` | Our checks on steps 3 and 4, run without Workbench: unzips, parses, only known types, every link joins existing slots, reads back as the same logic, the station is otherwise unchanged, every block cites its source; every graphic ord is a point of the station |

Why these stations: the Reflow demo station named in `CLAUDE.md` §5 needs a sign-in to download, so the write-back is
tested on the stand-in and on a real public station instead. If you have the Reflow demo or any real station you may
share, add it to `returned/` and we will run the write-back on it too.

The station `.bog` is a skeleton to start programming from, not a running station: it has no users, no platform
settings and no device addresses yet. Open it as a file, or paste its `Drivers/BacnetNetwork` into a new station.

The logic and graphics are generated outputs to check and finish, not a commissioned program. Block and slot names
follow the kitControl and kitPx documentation; we have not opened them in Workbench ourselves, which is what point 6
is for. Blocks from a sequence not yet confirmed carry `pm:status = proposed`.
