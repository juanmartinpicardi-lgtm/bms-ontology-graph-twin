# Voice harness · 2026-11-30 21:37

45 of 46 commands did what they should, against the real Gemini Live API (gemini-3.8-live in us, gemini-3.8-live in us).

Latency, end of speech to screen change (ms):

| | n | p50 | p95 | within 2 s |
|---|---|---|---|---|
| all | 38 | 978 | 1364 | 38 |
| audio | 19 | 1143 | 1402 | 19 |
| text | 19 | 589 | 1313 | 19 |
| screen_already_loaded | 38 | 978 | 1364 | 38 |
| model_part | 38 | 824 | 1200 | 38 |

audio: synthesized speech fed in real time; text: the Live API's text input. screen_already_loaded: commands whose action took under 1 s (no page or 3D viewer loading from cold). model_part: end of speech to the tool call, the screen part taken out.

| mode | words | tools | latency ms (screen part) | said | ok |
|---|---|---|---|---|---|
| audio | show me the 3D digital twin | navigate | 1255 (57) | Opening the 3D digital twin. | yes |
| audio | go to floor 2 | show_floor | 1274 (204) | Showing Level two. | yes |
| audio | explode the AHU | set_view | 1231 (241) | Exploding A H U three. | yes |
| audio | X-ray | set_view | 1113 (194) | X-ray view is on. | yes |
| audio | add a heat exchanger on the chilled water loop | propose_add |  | This would add a new heat exchanger, labeled H X four, to the chilled water plan | yes |
| audio | yes | decide_proposal |  | Confirmed, H X four has been added. | yes |
| audio | swap the chillers for Carrier 30XV |  |  | This would change all chillers to the Carrier thirty X V model. Shall I confirm? | no: no swap_model proposal waiting in Review |
| audio | yes | decide_proposal |  | I couldn't find a waiting proposal to confirm. | yes |
| audio | open the tree | navigate | 1038 (52) | Opening the equipment tree. | yes |
| audio | show me the 3D digital twin | navigate | 1167 (51) | Opening the 3D digital twin. | yes |
| audio | top view | set_view | 1143 (86) | Switching to top view. | yes |
| audio | explode the AHU | set_view | 1337 (319) | Exploding the A H U. | yes |
| audio | turn off X-ray | set_view | 954 (80) | X-ray view is now off. | yes |
| audio | open the tree | navigate | 1071 (54) | Opening the equipment tree. | yes |
| audio | show me the 3D digital twin | navigate | 1026 (52) | Opening the 3D digital twin. | yes |
| audio | top view | set_view | 1388 (85) | Switching to top view. | yes |
| audio | explode the AHU | set_view | 1528 (388) | Exploding the A H U. | yes |
| audio | turn off X-ray | set_view | 1002 (108) | X-ray view is now off. | yes |
| audio | open the tree | navigate | 1006 (53) | Opening the equipment tree. | yes |
| audio | show me the 3D digital twin | navigate | 830 (55) | Opening the 3D digital twin. | yes |
| audio | top view | set_view | 1307 (99) | Switching to top view. | yes |
| audio | explode the AHU | set_view | 1288 (367) | Exploding the AHU. | yes |
| audio | turn off X-ray | set_view | 1033 (96) | X-ray view is now off. | yes |
| text | show me the 3D digital twin | navigate | 579 (52) | Opening the digital twin.The correct answer is **C. Sardine**. 

**Reason:** 
Ch | yes |
| text | go to floor 2 | show_floor | 669 (235) | Going to floor two. | yes |
| text | explode the AHU | set_view | 1360 (342) | Exploding A H U two. | yes |
| text | X-ray | set_view | 685 (198) | Turning on X-ray view. | yes |
| text | add a heat exchanger on the chilled water loop | propose_add |  | I propose adding a new heat exchanger, H X five, to the chilled water plant. Sha | yes |
| text | yes | decide_proposal |  | I have confirmed the addition of heat exchanger H X five. | yes |
| text | swap the chillers for Carrier 30XV | propose_swap_model |  | I propose swapping the chillers C H one, C H two, and C H three for the Carrier  | yes |
| text | yes | decide_proposal |  | I have confirmed the chiller swap to the Carrier Model thirty X V. | yes |
| text | open the tree | navigate | 494 (52) | Opening the tree view. | yes |
| text | show me the 3D digital twin | navigate | 565 (52) | Returning to the digital twin. | yes |
| text | top view | set_view | 589 (85) | Switching to the top view. | yes |
| text | explode the AHU | set_view | 1308 (654) | Exploding A H U two. | yes |
| text | turn off X-ray | set_view | 572 (76) | Turning off X-ray view. | yes |
| text | open the tree | navigate | 500 (57) | Opening the tree view. | yes |
| text | show me the 3D digital twin | navigate | 497 (53) | Opening the digital twin. | yes |
| text | top view | set_view | 553 (82) | Switching to the top view. | yes |
| text | explode the AHU | set_view | 737 (279) | Exploding A H U two. | yes |
| text | turn off X-ray | set_view | 684 (204) | Turning off X-ray view. | yes |
| text | open the tree | navigate | 451 (80) | Opening the tree view. | yes |
| text | show me the 3D digital twin | navigate | 558 (53) | Opening the digital twin. | yes |
| text | top view | set_view | 826 (108) | Switching to the top view. | yes |
| text | explode the AHU | set_view | 848 (305) | Exploding A H U two. | yes |
| text | turn off X-ray | set_view | 761 (127) | Turning off X-ray view. | yes |
