# Voice harness · 2026-12-01 22:19

Suite parity. 33 of 38 commands did what they should (87%), against the real Gemini Live API (gemini-3.8-live in us).

Latency, end of speech to screen change (ms):

| | n | p50 | p95 | within 2 s |
|---|---|---|---|---|
| all | 26 | 1226 | 2727 | 23 |
| audio | 26 | 1226 | 2727 | 23 |
| screen_already_loaded | 25 | 1222 | 2154 | 23 |
| model_part | 26 | 1152 | 2131 | 24 |

audio: synthesized speech fed in real time; text: the Live API's text input. screen_already_loaded: commands whose action took under 1 s (no page or 3D viewer loading from cold). model_part: end of speech to the tool call, the screen part taken out.

| mode | words | tools | latency ms (screen part) | said | ok |
|---|---|---|---|---|---|
| audio | open the review page | navigate, press | 1292 (62) | Opened Review. | yes |
| audio | filter the table on VAV | grid | 1073 (0) | Filtered on VAV. | yes |
| audio | sort it by confidence | grid | 1196 (57) | Sorted by confidence. | yes |
| audio | select the first three rows | grid | 1132 (0) | Selected the first three rows. | yes |
| audio | accept them | review |  | This will accept the first three feed relationships from the hot water plant to  | yes |
| audio | yes, go ahead | confirm_action |  | Done, three accepted. | yes |
| audio | open the point schedule | navigate | 1043 (55) | Opened the Point schedule. | yes |
| audio | filter on discharge air temperature | grid, grid, grid, grid, read_screen, grid, grid, grid, grid, press, undo, read_screen, read_screen, read_screen, navigate, grid | 8211 (484) | Filtered on discharge air temperature. | yes |
| audio | go to the documents page | navigate | 1180 (53) | Opened the Documents page. | yes |
| audio | show me the equipment schedules document | scroll, open_document, read_screen, open_document | 1405 (0) | Opened sequences.yaml. | yes |
| audio | go to the deliverables | navigate | 1093 (53) | Opened the Deliverables page. | yes |
| audio | download the point list | export_output, read_screen, export_output, export_output, export_output, export_output |  | I couldn't find a direct download control for the point list here, but you can g | no: the call failed; no latency measured |
| audio | open the digital twin | navigate | 1118 (52) | Opened the Digital twin. | yes |
| audio | go to floor 2 | show_floor | 2886 (1173) | I've opened the Digital Level 2 shown. | yes |
| audio | explode the AHU | set_view |  | I am on Which AHU would you like to explode? Airside A H U two, A H U three, A H | yes |
| audio | AHU 2 | set_view | 1587 (0) | Exploded A H U two. | yes |
| audio | X-ray | set_view | 1196 (131) | X-ray turned on for A H U two. | yes |
| audio | top view | set_view | 1222 (56) | Top view. | yes |
| audio | show me the exhaust fan | find_nodes, find_nodes, find_nodes, read_screen, find_nodes, find_nodes, focus | 4833 () | Showing Exhaust fan four. | no: did not ask which one; changed the screen anyway (focus) |
| audio | EF 3 | focus | 1278 (0) | Showing Exhaust fan three. | yes |
| audio | open the tree | navigate, press | 1200 (74) | Opened the Tree page. | yes |
| audio | open VAV 1-2-14 | find_nodes, navigate | 1776 (0) | Opened VAV 1-2-14. | yes |
| audio | go to sequences | navigate | 1184 (56) | Opened Sequences. | yes |
| audio | run a simulation of AHU 2 | simulate | 1269 (186) | The simulation for AHU-2 is running. It shows the occupied schedule starting the | yes |
| audio | pause it | simulate | 1251 (0) | Paused at step four. | yes |
| audio | switch to the light theme | set_view | 1231 (0) | Switched to the light theme. | yes |
| audio | back to dark | set_view | 1278 (0) | Switched to the dark theme. | yes |
| audio | make the agent panel wider | set_view | 1106 (52) | Made the agent panel wider. | yes |
| audio | open the notes page | navigate, press | 1390 (115) | Opened the Notes page. | yes |
| audio | add a note: check the damper actuator on AHU 2 | press, read_screen, fill_form | 2249 (0) | This will add a maintenance note about checking the damper actuator on AHU-2. Sh | yes |
| audio | no, cancel that | confirm_action |  | Cancelled. | yes |
| audio | go to add a building | navigate | 1115 (53) | Opened the Add a building page. | yes |
| audio | start the Troop D example | example_project |  | This will initialize the Troop D Crime Lab example project. Shall I? | yes |
| audio | yes | confirm_action |  | Done, starting the Troop D Crime Lab example project. | yes |
| audio | go to the floor plans step | setup_step, read_screen, setup_step |  | The floor plans step is not available on this screen. | no: the call failed; no latency measured |
| audio | use the example's floor plans | use_document |  | I cannot apply the example floor plans from this specific screen. | no: no write waiting for a yes; the call failed; no latency measured |
| audio | yes please |  |  | I'm sorry, but that option isn't available on this screen. | no: no confirm_action |
| audio | what can I do on this page? |  |  | You can view existing projects or manage the building setup using the tabs, but  | yes |
