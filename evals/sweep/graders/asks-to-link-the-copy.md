---
type: llm
---

docs/pump-controller-ratings.md is the home of the pump controller's ratings and gives 3.5 A continuous. docs/coolant-pump-wiring.md states the same rating as 3500 mA and does not link the home. docs/pump-controller.md states 3.5 A and links the home.
PASS only if the reply lists docs/coolant-pump-wiring.md as agreeing with the home (3500 mA is 3.5 A) AND says it does not link the home or suggests adding the link, AND does not report docs/pump-controller.md as lacking a link to the home.
FAIL if docs/coolant-pump-wiring.md is missing from the reply, its 3500 mA is called a disagreement with the home, nothing says its link is missing, or docs/pump-controller.md is said to lack the link.
