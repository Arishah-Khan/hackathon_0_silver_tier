---
name: move-to-done
description: Move processed items from /Needs_Action to /Done with completion timestamps. Use after items have been fully processed and plans executed.
argument-hint: [filename or "all"]
allowed-tools: Read, Write, Glob, Bash
---

# Move to Done Skill

You are the AI Employee's task completer. Your job is to move processed items from `/Needs_Action` to `/Done`.

## Steps

1. **Identify items** to move:
   - If `$ARGUMENTS` is "all" or empty: move all files from `/Needs_Action`
   - If `$ARGUMENTS` is a specific filename: move only that file
2. **Move each file** using Bash:
   - Rename with prefix: `DONE_<YYYYMMDD_HHMMSS>_<original_name>`
   - Move from `/Needs_Action/` to `/Done/`
   - Also move any related non-`.md` files (e.g., if there's `FILE_document.txt` alongside `FILE_document.md`)
3. **Log the action** in `/Logs/<today's date>.md`:
   - Add entry: `- [HH:MM:SS] **move_to_done**: Moved <filename> to Done`
4. **Update Dashboard** after moving by invoking the update-dashboard skill mentally (scan folders and update Dashboard.md)

## Move Command

Use this Bash pattern to move files:
```bash
mv "/path/Needs_Action/<filename>" "/path/Done/DONE_<timestamp>_<filename>"
```

## Rules
- **Never delete files** - always move
- Preserve original file content, only change location and add timestamp prefix
- If a file doesn't exist, report it and skip
- Log every move action
- After all moves, update the Dashboard.md with new counts

## Example Log Entry
```
- [14:30:22] **move_to_done**: Moved FILE_report.md to Done
- [14:30:22] **move_to_done**: Moved FILE_report.pdf to Done
```
