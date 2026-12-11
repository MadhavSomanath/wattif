# WattIf

Read /Users/zero/Documents/Claude/handoffs/wattif/WattIf.md in full before planning or writing code. It holds the decision, data sources (with verified API details), cost model, pitfalls, build phases and open questions.

- Standalone project: no code, data or references from the user's other projects.
- Follow the phases in the handoff §9 in order; each phase ends with its check.
- Only use data published before the decision time (09:00 UK, D-1) when building features.
- Keep data/ out of git. Save raw pulls untouched, with the pull date in the file name.
- Label stand-ins (Market Index price, national demand as supplier proxy, market share) wherever results appear.
- The Explain feature never computes numbers; it only rewords figures it is given.
- Free or local models only for the Explain button.
- Ask before every push.
- When a pitfall or open question is resolved, update the handoff's §7 and §14.
