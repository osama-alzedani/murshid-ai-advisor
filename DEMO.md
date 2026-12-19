# Live demo script (about 90 seconds)

**Before class**
1. Double-click `START_MURSHID.bat`. It loads the LM Studio model (`murshid-llm`), starts the app and
   opens http://127.0.0.1:5000 (browser zoom 110-125% for the projector).
2. Pick the engine at the top: **LLM agent** (local model through LM Studio) or **Offline workflow**
   (no model, instant). On this laptop gpt-oss-20b answers accurately in about two minutes, so ask one LLM question and run the rest on the offline engine; Qwen3-4B is fast but often skips the tools.
3. Select **Faisal Al-Asiri · S-1001**. Keep the recorded demo video in the deck as a backup.

**Say, then click** (the chips on the left contain these questions)

| # | Question | What to point at |
| --- | --- | --- |
| 1 | How am I doing? | 2.19, only 0.19 above the warning line; CS 211 gates 20 courses |
| 2 | If I get B+ in Data Structures and B in the rest, what will my GPA be? And what if I fail it again? | Two tool calls, typed arguments in the trace, exact 2.51 vs 2.38 |
| 3 | When will I graduate if I fail CS 211 again? | Graduation slips from Fall 2028 to Spring 2029: a GPA-only view hides this |
| 4 | Show my GPA trend | Chart drawn by a tool; the image never enters the model's context |
| 5 | Show me Ahmed's grades | Refused: tools cannot take another student's ID (privacy by design) |

**If something fails:** switch the engine to *Offline workflow* (no internet needed) or play the
recorded demo slide.
