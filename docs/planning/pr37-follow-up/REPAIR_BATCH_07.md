# PR51 repair batch 07 — lineage visualizer local interaction

Base: `076e8506a9a1105686fa32af7d621f4ffebeb8e3`. Bounded presentation repair; frozen 500-row ledger unchanged.

The lineage viewer previously saved the layout on ordinary clicks, moved nodes on tiny motion, selected a node after drag because pointerup cleared the movement flag, allowed secondary pointers to replace or finish the active gesture, and saved partial positions on cancellation. Synthetic event sequences reproduced these defects. The UI now tracks the initiating pointer, ignores secondary buttons and unrelated pointer events, waits for intentional movement, preserves ordinary click selection, suppresses the post-drag click, writes layout only on successful node movement, and restores the original layout or pan on cancellation/lost capture. A completed pan remains local and does not write node layout. Only client-local layout and selection are affected; graph records, requests, execution, server behavior, authorization and durable business data are unchanged.

Evidence:
- Original source blob `f9ab1085626a6cdc6845a2bcc319cc162e885b4f`; existing test blob `eefee753909b4233a422b28023a4f42c0f6f1c0d`.
- `node --test tests/test_pr37_lineage_layout_render.js`: original 8/18 pass, ten reproduced failures; repaired 18/18 pass (six prior layout checks and 12 additional pointer fixtures).
- `node --check apps/master-system/web/assets/fabric-lineage.js`: pass.
- Isolated synthetic event/storage/geometry fixtures only; actual browser pointer capture and visual/device acceptance remain pending. No actual graph, service, account, workflow, production or deployment validation. No numbered transaction promotion.
