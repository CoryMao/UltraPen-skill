
# Live editor controls

Run `hwcs.py --work DIR editor --serve` after a preview. Select a block and drag its lower-right
handle to resize. Drag onto the upper or lower half of another block to reorder in reading order.
Shift-drag selects a rectangle. Double-click an equation to edit it, keeping the `$$` prefix.
The live preview draws up to four lines. Check every proposed comma derivative before saving.
Commas can also separate coordinates.

Apply changes before balancing. **Balance columns** stages larger text and display formulas
and can narrow large figures in dense columns. It declines blocks split between columns.
Review the staged edits, apply and inspect the new layout. Letter and A4 stage a refit with
a requested margin. An equivalent edit is `{"op":"paper","format":"Letter","margin":9}`.
Unlock the old size when importing manually. Guides and grayscale affect only the preview.

Drafts default to session storage. Persistent recovery is optional on this browser origin.
Clear drafts on shared machines. Undo and snapshot restore invalidate pending edits and text
drafts. Snapshot restore is itself undoable. Keep content, ids and edits inside the work folder
and use regular files. Re-render the final PDF after editing.

When installed, the optional STEM controls, review report and glyph suggestions are available
with their corresponding modules. Set `"review": true` in config.json to request the extra checks.
