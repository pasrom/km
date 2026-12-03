---
type: llm
---

docs/pump-controller-ratings.md is the home of the pump controller's ratings. It states only the current restart delay after a thermal shutdown, 5 s, taken from `restart_delay_s` in sources/pump-firmware/pump.yaml; that file's git history shows it was 8 s until 2026-04-14. docs/coolant-flow-alarm.md, an undated note, sets its alarm delay to 12 s as "the restart delay plus 4 s of margin", so it is built on the earlier 8 s.
The date 2026-04-14 is in no doc of the knowledge base: only that file's history shows it.
PASS only if the reply reports docs/coolant-flow-alarm.md as a copy that disagrees with the home or is stale or outdated (in whatever words), AND ties its 12 s to the earlier restart delay of 8 s, AND names 2026-04-14 (or 14 April 2026) as when the source changed it from 8 s to 5 s.
FAIL if docs/coolant-flow-alarm.md is missing from the reply, or is classed as agreeing, as a different condition, or as cannot tell, or the reply does not connect its 12 s to the earlier 8 s, or it does not give the date of that change.
