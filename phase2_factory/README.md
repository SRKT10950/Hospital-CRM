# Healthcare CRM — Phase 2 factory
Copy this folder into the existing repository as `phase2_factory` (do not overwrite application files). Open the repository in Antigravity and instruct it to read `phase2_factory/MASTER_PROMPT.md` and execute the next ready task.

Run from repository root:
```
python phase2_factory/factory.py status
python phase2_factory/factory.py next
python phase2_factory/factory.py done P2-AUD-001 --evidence path/to/audit.md
```
The factory tracks dependencies; it does not invoke an AI agent or independently verify evidence. Mark done only after acceptance checks pass. Phase 1 is assumed complete based on reported status, not verified against source code.
