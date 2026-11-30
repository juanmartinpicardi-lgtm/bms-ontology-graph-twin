# Checklist (one page): Niagara package, steps 1 and 2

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

**6. Later steps.** Wiresheet logic and HTML5 graphics are not in this pack (steps 3 and 4 come next). Skip.

Return: `RESULTS.md` filled in, screenshots named `1-open.png`, `2-tree.png`… and the station diff, all in
`returned/`.
