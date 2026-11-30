# Voice harness · 2026-11-30 14:02

46 of 46 commands did what they should, against the real Gemini Live API (gemini-3.8-live in us, gemini-3.8-live in us).

Latency, end of speech to screen change (ms):

| | n | p50 | p95 | within 2 s |
|---|---|---|---|---|
| all | 38 | 994 | 2619 | 33 |
| audio | 19 | 1135 | 2702 | 16 |
| text | 19 | 524 | 2232 | 17 |
| screen_already_loaded | 31 | 805 | 1338 | 31 |
| model_part | 38 | 730 | 1194 | 38 |

audio: synthesized speech fed in real time; text: the Live API's text input. screen_already_loaded: commands whose action took under 1 s (no page or 3D viewer loading from cold). model_part: end of speech to the tool call, the screen part taken out.

| mode | words | tools | latency ms (screen part) | said | ok |
|---|---|---|---|---|---|
| audio | show me the 3D digital twin | navigate | 1283 (77) | I've opened the 3D digital twin for you. | yes |
| audio | go to floor 2 | show_floor | 1173 (198) | Showing Level 2. | yes |
| audio | explode the AHU | set_view | 4254 (2875) | I've exploded AHU two. | yes |
| audio | X-ray | set_view | 1352 (169) | X ray is turned on. | yes |
| audio | add a heat exchanger on the chilled water loop | propose_add |  | This would add heat exchanger H X five to the chilled water loop. Shall I confir | yes |
| audio | yes | decide_proposal |  | I've confirmed adding heat exchanger H X five. | yes |
| audio | swap the chillers for Carrier 30XV | propose_swap_model |  | This would swap the chillers CH one, CH two, and CH three for Carrier thirty X V | yes |
| audio | yes | decide_proposal |  | I've confirmed the swap to Carrier thirty X V. | yes |
| audio | open the tree | navigate | 1010 (156) | I've opened the tree view. | yes |
| audio | show me the 3D digital twin | navigate | 1058 (51) | Digital twin opened. | yes |
| audio | top view | set_view | 1190 (95) | switching to the top view. | yes |
| audio | explode the AHU | set_view | 2407 (1429) | I've exploded AHU two. | yes |
| audio | turn off X-ray | set_view | 965 (73) | I've turned off X ray | yes |
| audio | open the tree | navigate | 1084 (79) | I've opened the tree view. | yes |
| audio | show me the 3D digital twin | navigate | 1002 (52) | The digital twin is now visible. | yes |
| audio | top view | set_view | 1323 (131) | I've switched to the top view. | yes |
| audio | explode the AHU | set_view | 2530 (1347) | I've exploded AHU two. | yes |
| audio | turn off X-ray | set_view | 986 (87) | I've turned off X ray. | yes |
| audio | open the tree | navigate | 1135 (59) | I've opened the tree view. | yes |
| audio | show me the 3D digital twin | navigate | 805 (52) | The digital twin is now on screen. | yes |
| audio | top view | set_view | 1055 (99) | I've switched to the top view. | yes |
| audio | explode the AHU | set_view | 1648 (813) | I've exploded AHU two. | yes |
| audio | turn off X-ray | set_view | 977 (89) | I've turned off X ray. | yes |
| text | show me the 3D digital twin | navigate | 391 (62) | Opening the digital twin. | yes |
| text | go to floor 2 | show_floor | 524 (172) | Showing Level two. | yes |
| text | explode the AHU | set_view | 2133 (1778) | Exploding A H U three. | yes |
| text | X-ray | set_view | 654 (197) | Turning on X-ray view. | yes |
| text | add a heat exchanger on the chilled water loop | propose_add |  | I propose to add a new heat exchanger, HX-six, to the chilled water loop. Shall  | yes |
| text | yes | decide_proposal |  | I have added the heat exchanger to the chilled water loop. | yes |
| text | swap the chillers for Carrier 30XV | propose_swap_model |  | I propose to swap the chillers for the Carrier thirty X-V model. Shall I confirm | yes |
| text | yes | decide_proposal |  | I have swapped the chillers to the Carrier model. | yes |
| text | open the tree | navigate | 445 (183) | Opening the tree view. | yes |
| text | show me the 3D digital twin | navigate | 436 (53) | Opening the digital twin. | yes |
| text | top view | set_view | 487 (85) | Showing the top view. | yes |
| text | explode the AHU | set_view | 1773 (1067) | Exploding A H U three. | yes |
| text | turn off X-ray | set_view | 552 (97) | Turning off X-ray view. | yes |
| text | open the tree | navigate | 429 (56) | Opening the tree view. | yes |
| text | show me the 3D digital twin | navigate | 445 (52) | Opening the digital twin. | yes |
| text | top view | set_view | 489 (95) | Showing the top view. | yes |
| text | explode the AHU | set_view | 1508 (1078) | Exploding A H U three. | yes |
| text | turn off X-ray | set_view | 593 (115) | Turning off X-ray view. | yes |
| text | open the tree | navigate | 455 (68) | Opening the tree view. | yes |
| text | show me the 3D digital twin | navigate | 494 (75) | Opening the digital twin. | yes |
| text | top view | set_view | 549 (100) | Showing the top view. | yes |
| text | explode the AHU | set_view | 3121 (2597) | Exploding A H U three. | yes |
| text | turn off X-ray | set_view | 770 (219) | Turning off X-ray view. | yes |
