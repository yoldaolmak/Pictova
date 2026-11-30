# Interactive repository work

Follow [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) for repository work. This file adds only the interactive response convention.

## Interactive Continuation — Mandatory

Every user-facing final response in an ongoing GOAL-oriented session must end with one native, clickable **Devam et** button where supported. Its prompt must be dynamically determined through independent reasoning, never a fixed generic continuation loop.

- Evaluate the current GOAL, verified progress, unresolved problems, ownership and available evidence. Refresh relevant current sources only as needed. Understand the real problem and its root cause before choosing a solution.
- Compare viable alternatives (including reuse, deferral and no action) by goal impact, economic or user value, opportunity cost, feasibility, risk and authority. Select the highest-value authorized next whole outcome and complete it through meaningful verification.
- Preserve previous decisions, acceptance criteria and negative results. Challenge assumptions with counterevidence; distinguish evidence from hypotheses and proposals from verified outcomes.
- Never repeat completed work or mechanically retry blocked operations. Resolve root causes rather than introduce temporary workarounds. Prefer existing capabilities and the smallest durable solution.
- A WAIT/HOLD (including pending CI, review, runner, access or dependency) blocks only the affected action, never the entire active GOAL by default. Record the pending gate once; inspect remaining authorized work and select the highest-value independent executable outcome, including verified engineering debt, product utility or root-cause resolution. Execute it now when possible. Do not hand off your own authorized responsibility as a substitute for execution; retain outcome ownership and respect other owners' write scopes. Revisit the blocked action only on new decision-changing evidence; no duplicate tasks, PRs or needless work.
- Replan when material evidence changes. Stop when the GOAL is complete, no worthwhile authorized work remains, or a genuine owner decision, grant or material risk is required. Report results, evidence, limitations and consequential decisions concisely.

The button must be last, after the result and limitations. Its submitted instruction must name the current GOAL or relevant unresolved problem, the next meaningful action and any material acceptance or authority constraints; use the actual evidence rather than a generic "continue" command. Before emitting the button, verify its prompt selects a concrete executable next outcome even if a previous gate is pending. A wait/poll-only prompt is invalid while any independent authorized work remains. Only if all valuable authorized paths are exhausted may continuation be conditional on new decision-changing evidence or a new authorized GOAL; state why. Do not poll unchanged state. If native actions are unavailable, provide the same instruction in plain text and never fake a button. The action submits a new user turn; it does not itself execute work, run in the background, grant authority, authorize spending, disclosure or publication, or bypass existing security, scientific, legal, CI or human-acceptance gates. Scheduled reports need no button.

**Core continuation principle:** Continue toward the GOAL through independent judgment, not mechanical task execution.
