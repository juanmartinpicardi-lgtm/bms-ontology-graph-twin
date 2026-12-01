# Checklist (one page): Niagara package, steps 1 to 4

Follows plan-delivery §6.7. Tick each box in `RESULTS.md`; a screenshot for every point marked 📷.

**1. The files open with no errors or warnings.** 📷
- Workbench: File > Open > Open File… > `files/troop_d_station.bog`. Expand Config/Drivers/BacnetNetwork. Note any
  error dialog, red icon or line in the Application Director / console.
- Also open both `writeback_*_tagged_copy.bog` files the same way.
- Optional: in a new station (New Station wizard), paste `Drivers/BacnetNetwork` from the skeleton; save and restart
  the station; note anything the station log says while starting.

**2. The folder tree matches the equipment list, and point names match the point schedule.** 📷
- Trunks `MSTP_1, MSTP_2, MSTP_3`, then one device per controller (`VAV01_C`…), each with `points/<unit>` folders.
- Compare 5 folders of your choice with `troop_d_points.csv` (columns Slot path (ord), Point).

**3. Tags show on the points; a tag search finds the right points.** 📷
- Right-click a point > Edit Tags: Haystack tags (`hs:`) and `brick:class` show; the Haystack ones show as known
  (from the Haystack dictionary), `brick:` and `pm:` as ad hoc.
- Search side bar (NEQL), on the station or the opened file, and write the count found:

| Search | NEQL | Expected |
|---|---|---|
| Discharge air temperature sensors | `hs:discharge and hs:air and hs:temp and hs:sensor` | 57 |
| Zone air temperature sensors | `hs:zone and hs:air and hs:temp and hs:sensor` | 56 |
| VAV boxes (equipment folders) | `hs:vav and hs:equip` | 56 |
| Points with a Brick class of Damper_Position_Command | `brick:class = 'Damper_Position_Command'` | 61 |

**4. The point count per folder equals ours; histories and alarms are where we put them.** 📷
- For 5 folders, compare the number of points, history extensions and alarm extensions with
  `troop_d_folder_counts.csv`. Open one history extension (interval 15 min, enabled) and one alarm extension
  (out of range: limits set, alarm class `defaultAlarmClass`).
- Note: the out-of-range limits are set, but whether low/high limits are *enabled* by default is to confirm here.

**5. Write-back: the tags change nothing else, and can be undone.** 📷 + station diff
- Open `writeback_owner_station_original.bog` and `writeback_owner_station_tagged_copy.bog`. Export both to XML
  (or use any compare tool on the two `file.xml` inside the zips) and save the diff to `returned/`.
- Expected: only tag slots added: 3,334 tags on 479 points and 47 folders, exactly as
  `writeback_owner_station_diff.csv` lists; 368 points left untagged (not reviewed). Nothing else differs.
- The same on `writeback_nhaystack_simple_*` (a real Niagara 4 station): 37 tags on 10 points.
- Undo: the original file is the undo (our app keeps it and restores the copy to it byte for byte). Open the original
  again and confirm it has no `hs:` tags.

**6. Wiresheet logic runs; graphics show live values.** 📷
- Logic: open `files/troop_d_logic.bog` > `Logic`. Open the wiresheet of `/Logic/VAV01` (vav, 24 blocks), `/Logic/AHU01` (ahu, 23 blocks), `/Logic/Chilled_Water_System` (chw_plant, 7 blocks). Note any block shown as an unknown
  type (red), any link Workbench drops, and whether the block and slot names are right (kitControl `LoopPoint`,
  `Reset`, `And`, `Or`, `GreaterThan`, `LessThan`, `NumericSwitch`, `BooleanSwitch`, `Maximum`, `Minimum`,
  `Multiply`, `BooleanDelay`: names taken from the documentation, to confirm).
- On one block, Edit Tags: `pm:cite` shows the sequence statement; compare with `troop_d_logic_blocks.csv`.
- Optional, in simulation: paste `Drivers` and `Logic` into a new station; the proxy points have no device, so set
  one loop's input point to a test value (override, or replace the link with a constant) and check the loop output
  moves the way the sequence says. Note what the station log says.
- Graphics: unzip `troop_d_graphics.zip`. Open `px/` files `AHU01`, `CH01a`, `CHW_PLANT`, `CWP01` in Workbench (Px editor): widgets show, no unknown type
  (kitPx `BoundLabel`, converters `ObjectToString`, to confirm). Bindings resolve when the station with the points
  is open.
- HTML5: put `html/` in that station's file space (for example `^graphics/`) and open one page in a browser through
  the station (`https://<station>/ord/file:^graphics/html/<unit>.html`): the header says connected and values show.
  Opened from disk, the page says it is not connected; that is expected.
- The same, quickly, on `nhaystack_simple_logic.bog` and `nhaystack_simple_graphics.zip` (a real Niagara 4 station).

Return: `RESULTS.md` filled in, screenshots named `1-open.png`, `2-tree.png`… and the station diff, all in
`returned/`.
