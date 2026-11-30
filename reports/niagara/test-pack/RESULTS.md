# Results form: Niagara package, steps 1 and 2

Tester: ______________________  Date: ____________  Workbench / Niagara version: ______________

| # | Check | Pass / Fail | What you saw (errors, counts, notes) | Screenshot file |
|---|---|---|---|---|
| 1a | Station skeleton opens with no errors or warnings | | | |
| 1b | Both tagged copies open with no errors or warnings | | | |
| 1c | (optional) Pasted into a new station; it saves and restarts cleanly | | | |
| 2a | Folder tree: trunks, controllers, one folder per unit | | | |
| 2b | Point names match the point list (5 folders checked) | | | |
| 3a | Haystack tags and brick:class show on points (Edit Tags) | | | |
| 3b | Search: Discharge air temperature sensors (expected 57) | | found: | |
| 3c | Search: Zone air temperature sensors (expected 56) | | found: | |
| 3d | Search: VAV boxes (equipment folders) (expected 56) | | found: | |
| 3e | Search: Points with a Brick class of Damper_Position_Command (expected 61) | | found: | |
| 4a | Point count per folder equals folder_counts.csv (5 folders) | | | |
| 4b | History extensions: where listed, interval 15 min, enabled | | | |
| 4c | Alarm extensions: where listed, limits and alarm class right | | | |
| 5a | Owner station: original vs tagged copy differ only by tags | | | |
| 5b | Real station: original vs tagged copy differ only by tags | | | |
| 5c | Original has no hs: tags (undo restores it) | | | |
| 6 | Later steps (wiresheet, graphics) | n/a | not in this pack | |

Anything else we should know:



Return this file, the screenshots and the station diff in `returned/`.
