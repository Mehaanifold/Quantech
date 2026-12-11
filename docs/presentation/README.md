# Project presentation

[Open the editable 12-slide deck](QUANTECH.pptx). It covers the user workflow, architecture, data scope, actual model comparisons, allocation constraints, historical evaluation, liquidity, sector shocks, simulations, governance and release setup.

All tables and the architecture diagram are native editable slide objects. The portfolio-entry image is an actual dashboard capture. Full citations and presenter cues are in the speaker notes. [outline.json](outline.json) provides a plain-text outline. Read [the reviewer walkthrough](../DEMO.md) for the live demonstration and [the generated release results](../../artifacts/release/RESULTS.md) for full-precision evidence.

The deck was exported with Artifact Tool and checked for package integrity, layout, font consistency, native table ownership, saved speaker notes and re-import. Every slide was rendered and visually reviewed. This is not a claim that a manual PowerPoint or Google Slides edit/save test was performed. Source tables were checked against the frozen artifacts; the sector P&L adds to INR -235,000.

## Optional authoring

Opening the PPTX requires no authoring runtime. Rebuilding it uses the bundled Codex Artifact Tool runtime and presentations helpers, rather than the application dependencies. Set these absolute environment paths from your local bundled-runtime discovery:

- `RUNTIME_NODE_MODULES`: bundled Node packages containing `@oai/artifact-tool`.
- `RUNTIME_PYTHON`: bundled Python executable for the package validators.
- `PRESENTATION_SKILL_DIR`: presentations skill directory containing `container_tools`.

Run `node docs/presentation/build.mjs` from the repository root using the bundled Node executable. The finalizer will refuse to overwrite an existing deck. Preserve the reviewed output and set `PRESENTATION_OUTPUT` to a new `.pptx` filename, or build in a separate checkout. Private renders and validation receipts go into the ignored `.presentation-build` directory. Recheck the source figures and every rendered slide after any evidence or wording change.

The presentation is a research-project review, not an investor pitch or production approval.

The deck records the Phase 10 prototype release. The subsequent [calibration research](../CALIBRATION_AND_FINAL_EVALUATION.md) introduces a separate candidate and a pending prospective protocol; it does not replace the prototype described in the deck.
