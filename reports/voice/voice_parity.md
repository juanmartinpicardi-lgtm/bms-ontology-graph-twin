# Voice harness · 2026-12-02 17:40

Suite parity. 77 of 88 commands did what they should (88%), against the real Gemini Live API (gemini-3.8-live in us, gemini-3.8-live in us).

Latency, end of speech to screen change (ms):

| | n | p50 | p95 | within 2 s |
|---|---|---|---|---|
| all | 50 | 1208 | 2022 | 46 |
| audio | 28 | 1258 | 1841 | 26 |
| text | 22 | 953 | 1994 | 20 |
| screen_already_loaded | 49 | 1208 | 2024 | 45 |
| model_part | 50 | 1138 | 1866 | 48 |

audio: synthesized speech fed in real time; text: the Live API's text input. screen_already_loaded: commands whose action took under 1 s (no page or 3D viewer loading from cold). model_part: end of speech to the tool call, the screen part taken out.

| mode | words | tools | latency ms (screen part) | said | ok |
|---|---|---|---|---|---|
| audio | open the review page | press, navigate | 1188 (54) | Opened the Review page. | yes |
| audio | filter the table on VAV | grid | 1088 (0) | Filtered on VAV; one thousand fifty items match. | yes |
| audio | sort it by confidence | grid | 1208 (65) | Sorted by confidence in ascending order. | yes |
| audio | select the first three rows | grid | 1147 (0) | Selected the first three rows. | yes |
| audio | accept them | review |  | This will accept the three selected items. Shall I confirm? | yes |
| audio | yes, go ahead | confirm_action |  | Done, three accepted. | yes |
| audio | open the point schedule | navigate | 1155 (56) | Opened the Point schedule. | yes |
| audio | filter on discharge air temperature | grid |  | There's no point schedule yet because this building was mapped from point names  | yes |
| audio | open the data tables | navigate | 1098 (55) | Opened the Data tables. | yes |
| audio | filter on discharge air temperature | grid | 1208 (69) | Filtered on discharge air temperature; one hundred thirty-eight items match. | yes |
| audio | go to the documents page | navigate | 1301 (55) | Opened the Documents page. | yes |
| audio | show me the equipment schedules document |  |  | There's no equipment schedules document on this page. | yes |
| audio | open the sequences document | open_document | 1396 (0) | Opened the Sequences document. | yes |
| audio | go to the deliverables | navigate | 1192 (54) | Opened the Deliverables page. | yes |
| audio | download the point list | export_output |  | The point list is part of the Data tables, which is not built yet. Shall I build | yes |
| audio | yes, build it | confirm_action |  | Done, building the Data tables. | yes |
| audio | now download the point list | export_output | 2199 () | Downloading the point list now. | yes |
| audio | open the digital twin | navigate | 1192 (57) | Opened the Digital twin. | yes |
| audio | explode the AHU | set_view |  | Which AHU? There are four: Airside AHU two, Airside AHU three, Airside AHU four, | yes |
| audio | AHU 2 | set_view | 1456 (0) | Airside A H U two is now exploded. | yes |
| audio | X-ray | set_view | 1343 (147) | X ray is now on. | yes |
| audio | top view | set_view | 1297 (68) | Top view. | yes |
| audio | go to floor 2 | show_floor | 2038 (995) | Floor two. | yes |
| audio | explode the AHU on this floor | set_view | 1309 (167) | Airside A H U three is now exploded. | yes |
| audio | show me the exhaust fan | press | 2018 () | Exhaust fan four. | no: did not ask which one; changed the screen anyway (press) |
| audio | EF 3 | press | 1237 (0) | E F three is now on screen. | yes |
| audio | open the tree | navigate | 1261 (75) | Opened the Tree page. | yes |
| audio | open VAV 1-2-14 | navigate |  | There is no equipment called VAV one dash four dash fourteen in this project. | no: the call failed; no latency measured |
| audio | go to sequences | navigate | 1407 (54) | Opened the Sequences page. | yes |
| audio | run a simulation of AHU 2 | simulate | 1440 (750) | The simulation shows A H U two starting the supply fan and checking for proof of | yes |
| audio | pause it | simulate | 1233 (0) | Paused at step four. | yes |
| audio | switch to the light theme | set_view | 1196 (0) | Switched to the light theme. | yes |
| audio | back to dark | set_view | 1317 (0) | Switched to the dark theme. | yes |
| audio | make the agent panel wider | set_view | 1279 (55) | The agent panel is now four hundred pixels wide. | yes |
| audio | open the notes page | navigate | 1256 (82) | Opened the Notes page. | yes |
| audio | add a note: check the damper actuator on AHU 2 | press, fill_form, fill_form | 2073 (0) | This will add a note about A H U two to check the damper actuator. Shall I confi | yes |
| audio | no, cancel that | confirm_action |  | Cancelled adding the note. | yes |
| audio | go to add a building | navigate | 1162 (55) | Opened Add a building. | yes |
| audio | start the Troop D example | example_project |  | This will start a new building project using the Troop D Crime Lab example. Shal | yes |
| audio | yes | confirm_action |  | Done, starting the Troop D project. | yes |
| audio | go to the floor plans step | setup_step | 1474 (0) | Moved to the Floor plans step. | yes |
| audio | use the example's floor plans | use_document |  | This will use the example's floor plans document for this step. Shall I confirm? | yes |
| audio | yes please | confirm_action |  | Done, using the floor plans document. | yes |
| audio | what can I do on this page? | run_command |  | On this page, you can review floor plans, check specific rooms like the evidence | yes |
| text | open the review page | navigate, press | 587 (60) | The Review page is now open. | yes |
| text | filter the table on VAV | grid | 689 (0) | There are one thousand and fifty rows matching "VAV", such as VAV 1 dash two das | yes |
| text | sort it by confidence | grid | 689 (68) | The list is now sorted by confidence. | yes |
| text | select the first three rows | grid | 607 (0) | The first three rows are selected. | yes |
| text | accept them | review |  | This will accept the three selected items. Shall I? | yes |
| text | yes, go ahead | confirm_action |  | Done, three items accepted. | yes |
| text | open the point schedule | navigate | 996 (52) | The point schedule is now open. | yes |
| text | filter on discharge air temperature | grid |  | There is no point schedule yet. This building was mapped from a list of point na | yes |
| text | open the data tables | navigate | 534 (55) | The Data tables page is now open. | yes |
| text | filter on discharge air temperature | grid | 625 (72) | There are one hundred and thirty-eight rows for discharge air temperature, inclu | yes |
| text | go to the documents page | navigate | 2077 (54) | The Documents page is now open. | yes |
| text | show me the equipment schedules document |  |  | There is no equipment schedules document in this project. | yes |
| text | open the sequences document | open_document | 663 (0) | The sequences document is now open. | yes |
| text | go to the deliverables | press | 1433 (0) | The Deliverables page is now open. | no: no navigate call |
| text | download the point list | export_output |  | The point list needs to be built before it can be downloaded. Shall I build the  | yes |
| text | yes, build it | confirm_action |  | Done, building the data tables. | yes |
| text | now download the point list | export_output | 1896 () | Downloading the point list. | yes |
| text | open the digital twin | navigate | 1089 (57) | The digital twin is now open. | yes |
| text | explode the AHU | set_view |  | Which AHU would you like to explode: Airside AHU two, Airside AHU three, Airside | yes |
| text | AHU 2 | set_view | 910 (0) | Exploded A H U two. The | yes |
| text | X-ray | set_view | 1664 (146) | X-ray view on. | yes |
| text | top view | set_view | 1128 (73) | Top view of A H U two. | yes |
| text | go to floor 2 | show_floor | 1673 (1063) | Showing Level two. | yes |
| text | explode the AHU on this floor | set_view | 1329 (162) | Exploded A H U three. | yes |
| text | show me the exhaust fan | find_nodes |  | Which exhaust fan would you like to see: E F one, E F two, E F three, or E F fou | yes |
| text | EF 3 | focus | 763 (0) | Showing E F three. | yes |
| text | open the tree | navigate, press | 801 (71) | The tree is now open. | yes |
| text | open VAV 1-2-14 | navigate | 814 (0) | The equipment page for VAV one dash two dash fourteen is now open. | yes |
| text | go to sequences | navigate, press | 2003 (62) | The Sequences page is now open. | yes |
| text | run a simulation of AHU 2 |  |  |  | no: no answer in 30 s (call speaking: ) |
| text | pause it |  |  |  | no: no answer in 30 s (call speaking: ) |
| text | switch to the light theme |  |  |  | no: no answer in 30 s (call speaking: ) |
| text | back to dark |  |  |  | no: no answer in 30 s (call speaking: ) |
| text | make the agent panel wider |  |  |  | no: no answer in 30 s (call speaking: ) |
| text | open the notes page |  |  |  | no: no answer in 30 s (call speaking: ) |
| text | add a note: check the damper actuator on AHU 2 |  |  |  | no: no answer in 30 s (call speaking: ) |
| text | no, cancel that |  |  |  | no: no answer in 30 s (call speaking: ) |
| text | go to add a building | simulate, navigate, press | 1832 (58) | The simulation starts with the schedule starting the supply fan at minimum speed | yes |
| text | start the Troop D example | example_project |  | This will start a building project using the example data for the Troop D Crime  | yes |
| text | yes | confirm_action |  | Done, starting the Troop D Crime Lab example. | yes |
| text | go to the floor plans step | setup_step | 1005 (0) | Going to the Floor plans step. | yes |
| text | use the example's floor plans | use_document |  | This will use the example's floor plans document. Shall I? | yes |
| text | yes please | confirm_action |  | Done, using the example's floor plans. | yes |
| text | what can I do on this page? |  |  | On this page, you can review the uploaded floor plans, check the rooms and space | yes |
