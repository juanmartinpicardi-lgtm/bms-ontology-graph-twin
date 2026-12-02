# Voice harness · 2026-12-02 17:47

Suite parity. 44 of 44 commands did what they should (100%), against the real Gemini Live API (gemini-3.8-live in us).

Latency, end of speech to screen change (ms):

| | n | p50 | p95 | within 2 s |
|---|---|---|---|---|
| all | 29 | 779 | 1866 | 28 |
| text | 29 | 779 | 1866 | 28 |
| screen_already_loaded | 29 | 779 | 1866 | 28 |
| model_part | 29 | 694 | 1843 | 28 |

audio: synthesized speech fed in real time; text: the Live API's text input. screen_already_loaded: commands whose action took under 1 s (no page or 3D viewer loading from cold). model_part: end of speech to the tool call, the screen part taken out.

| mode | words | tools | latency ms (screen part) | said | ok |
|---|---|---|---|---|---|
| text | open the review page | navigate | 657 (61) | The review page is ready to open, but first, may we record your work? | yes |
| text | filter the table on VAV | grid | 687 (0) | The table is filtered to show one thousand and fifty items related to VAVs. | yes |
| text | sort it by confidence | grid | 759 (65) | The review table is now sorted by confidence in ascending order. | yes |
| text | select the first three rows | grid | 1262 (0) | I have selected the first three rows. | yes |
| text | accept them | review |  | I will accept the three selected items. Shall I? | yes |
| text | yes, go ahead | confirm_action |  | Done, three accepted. | yes |
| text | open the point schedule | navigate | 542 (58) | Opening the point schedule. | yes |
| text | filter on discharge air temperature | grid |  | There is no point schedule for this building. I can build one from the plans and | yes |
| text | open the data tables | navigate | 672 (54) | I have opened the data tables. | yes |
| text | filter on discharge air temperature | grid | 666 (69) | The table is filtered to show one hundred and thirty-eight points related to dis | yes |
| text | go to the documents page | navigate | 500 (55) | I have opened the documents page. | yes |
| text | show me the equipment schedules document |  |  | There is no equipment schedules document available in this project. | yes |
| text | open the sequences document | open_document | 597 (0) | I have opened the sequences document. | yes |
| text | go to the deliverables | navigate | 649 (54) | I have opened the deliverables page. | yes |
| text | download the point list | export_output |  | I will build the data tables first so I can download the point list. Shall I? | yes |
| text | yes, build it | confirm_action |  | Done, I am building the data tables. I will let you know when it's ready to down | yes |
| text | now download the point list | export_output | 1650 () | I am now downloading the point list for you. | yes |
| text | open the digital twin | navigate | 987 (56) | I have opened the digital twin. | yes |
| text | explode the AHU | set_view |  | Which A H U would you like to explode? The choices are A H U two, A H U three, A | yes |
| text | AHU 2 | set_view | 874 (0) | I have exploded A H U two. | yes |
| text | X-ray | set_view | 717 (147) | I have turned on the X-ray view for A H U two. | yes |
| text | top view | set_view | 1775 (56) | I have set the view to the top view. | yes |
| text | go to floor 2 | show_floor | 1583 (939) | I have navigated to level two. | yes |
| text | explode the AHU on this floor | set_view | 787 (144) | I have exploded A H U three. | yes |
| text | show me the exhaust fan | focus |  | Which exhaust fan would you like to see? The choices are E F one, E F two, E F t | yes |
| text | EF 3 | focus | 868 (0) | I have focused on E F three. | yes |
| text | open the tree | navigate | 735 (83) | I have opened the tree view. | yes |
| text | open VAV 1-2-14 | navigate | 770 (0) | I have opened V A V one fourteen. | yes |
| text | go to sequences | navigate | 779 (67) | I have opened the sequences page. | yes |
| text | run a simulation of AHU 2 | simulate | 758 (662) | The simulation for A H U two is running. It starts the supply fan at minimum spe | yes |
| text | pause it | simulate | 904 (0) | I have paused the simulation at step five. | yes |
| text | switch to the light theme | set_view | 1926 (0) | I have switched to the light theme. | yes |
| text | back to dark | set_view | 819 (0) | I have switched back to the dark theme. | yes |
| text | make the agent panel wider | set_view | 810 (52) | I have made the agent panel wider. | yes |
| text | open the notes page | navigate | 791 (62) | I have opened the notes page. | yes |
| text | add a note: check the damper actuator on AHU 2 | fill_form, fill_form | 2632 (0) | I will add a maintenance note about checking the damper actuator on A H U two. S | yes |
| text | no, cancel that | confirm_action |  | I have cancelled adding the note. | yes |
| text | go to add a building | navigate | 668 (54) | I have opened the page to add a new building. | yes |
| text | start the Troop D example | example_project |  | I will start a new building using the Troop D Crime Lab example. Shall I? | yes |
| text | yes | confirm_action |  | Done, I have started the Troop D Crime Lab example project. | yes |
| text | go to the floor plans step | setup_step | 965 (0) | I have navigated to the floor plans step. | yes |
| text | use the example's floor plans | use_document |  | I will use the example's floor plans document for this step. Shall I? | yes |
| text | yes please | confirm_action |  | Done, I have applied the floor plans document from the example project. | yes |
| text | what can I do on this page? | run_command |  | Which item would you like me to explain? I can explain the floor plans document  | yes |
