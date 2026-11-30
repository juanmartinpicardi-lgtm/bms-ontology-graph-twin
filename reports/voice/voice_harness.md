# Voice harness · 2026-11-30 13:30

46 of 46 commands did what they should, against the real Gemini Live API (gemini-3.8-live in us, gemini-3.8-live in us).

Latency, end of speech to screen change (ms):

| | n | p50 | p95 | within 2 s |
|---|---|---|---|---|
| all | 37 | 1097 | 3452 | 30 |
| audio | 18 | 1230 | 2363 | 15 |
| text | 19 | 602 | 4125 | 15 |
| screen_already_loaded | 30 | 984 | 1784 | 29 |
| model_part | 37 | 864 | 1543 | 36 |

audio: synthesized speech fed in real time; text: the Live API's text input. screen_already_loaded: commands whose action took under 1 s (no page or 3D viewer loading from cold). model_part: end of speech to the tool call, the screen part taken out.

| mode | words | tools | latency ms (screen part) | said | ok |
|---|---|---|---|---|---|
| audio | show me the 3D digital twin | navigate | 1110 (79) | Opening the 3D digital twin. | yes |
| audio | go to floor 2 | show_floor | 1696 (533) | On floor two. | yes |
| audio | explode the AHU | set_view |  | Exploding the air handling unit. | yes |
| audio | X-ray | set_view | 1170 (169) | Turning on X-ray view. | yes |
| audio | add a heat exchanger on the chilled water loop | propose_add |  | This would add a new heat exchanger, HX-5, to the chilled water plant. Shall I c | yes |
| audio | yes | decide_proposal |  | I've added the heat exchanger. | yes |
| audio | swap the chillers for Carrier 30XV | propose_swap_model |  | This would update chillers CH-1, CH-2, and CH-3 to the Carrier thirty XV model.  | yes |
| audio | yes | decide_proposal |  | I've updated the chillers to the Carrier thirty XV model. | yes |
| audio | open the tree | navigate | 1051 (174) | Opening the tree view. | yes |
| audio | show me the 3D digital twin | navigate | 1453 (52) | Showing the 3D digital twin. | yes |
| audio | top view | set_view | 1856 (84) | Switching to the top view. | yes |
| audio | explode the AHU | set_view | 3411 (1925) | Exploding the air handling unit. | yes |
| audio | turn off X-ray | set_view | 1301 (61) | Turning off X-ray view. | yes |
| audio | open the tree | navigate | 1142 (105) | Opening the tree view. | yes |
| audio | show me the 3D digital twin | navigate | 1118 (53) | Showing the 3D digital twin. | yes |
| audio | top view | set_view | 1291 (104) | Switching to the top view. | yes |
| audio | explode the AHU | set_view | 2178 (1132) | Mhm. | yes |
| audio | turn off X-ray | set_view | 1086 (125) | Turning off X-ray view. | yes |
| audio | open the tree | navigate | 1083 (116) | Opening the tree view. | yes |
| audio | show me the 3D digital twin | navigate | 917 (53) | Showing the 3D digital twin. | yes |
| audio | top view | set_view | 1313 (121) | Switching to the top view. | yes |
| audio | explode the AHU | set_view | 2082 (1025) | Exploding the air handling unit. | yes |
| audio | turn off X-ray | set_view | 1097 (57) | Turning off X-ray view. | yes |
| text | show me the 3D digital twin | navigate | 421 (58) | Going to the digital twin.Here is the 3D digital twin. | yes |
| text | go to floor 2 | show_floor | 688 (216) | Showing Level 2. | yes |
| text | explode the AHU | set_view | 3616 (2835) | Exploding AHU 3. | yes |
| text | X-ray | set_view | 629 (228) | Turning on X-ray view. | yes |
| text | add a heat exchanger on the chilled water loop | propose_add |  | This would add a new heat exchanger, designated HX six, to the chilled water loo | yes |
| text | yes | decide_proposal |  | The heat exchanger has been added to the chilled water loop. | yes |
| text | swap the chillers for Carrier 30XV | propose_swap_model |  | This would update chillers CH 1, CH 2, and CH 3 to the Carrier 30XV model. Shall | yes |
| text | yes | decide_proposal |  | The chillers have been updated to the Carrier 30XV model. | yes |
| text | open the tree | navigate | 456 (108) | Opening the equipment tree. | yes |
| text | show me the 3D digital twin | navigate | 430 (78) | Returning to the digital twin. | yes |
| text | top view | set_view | 609 (153) | Switching to the top view. | yes |
| text | explode the AHU | set_view | 2805 (2272) | Exploding AHU 3. | yes |
| text | turn off X-ray | set_view | 629 (184) | Turning X ray off. | yes |
| text | open the tree | navigate | 8708 (196) | Opening the equipment tree. | yes |
| text | show me the 3D digital twin | navigate | 396 (53) | Showing the digital twin. | yes |
| text | top view | set_view | 488 (81) | Switching to the top view. | yes |
| text | explode the AHU | set_view | 2492 (2013) | Exploding AHU 3. | yes |
| text | turn off X-ray | set_view | 602 (110) | Turning X ray off. | yes |
| text | open the tree | navigate | 397 (62) | Opening the equipment tree. | yes |
| text | show me the 3D digital twin | navigate | 412 (52) | Showing the digital twin. | yes |
| text | top view | set_view | 474 (89) | Switching to the top view. | yes |
| text | explode the AHU | set_view | 1624 (1161) | Exploding AHU 3. | yes |
| text | turn off X-ray | set_view | 514 (127) | Turning X ray off. | yes |
