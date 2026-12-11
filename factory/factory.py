#!/usr/bin/env python3
"""Dependency-aware task queue for the Healthcare CRM Software Factory.

This runner orchestrates prompts and records evidence. A coding agent performs
implementation; this script does not pretend to generate source code itself.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "factory" / "factory_state.json"
TASKS = [
    ("FND-001", "Foundation and application shell", [], "modules/01_FOUNDATION.md"),
    ("PAT-001", "Patient Master", ["FND-001"], "modules/02_PATIENT_MASTER.md"),
    ("SET-001", "System Settings", ["FND-001"], "modules/03_SYSTEM_SETTINGS.md"),
    ("REC-001", "Receptionist Portal", ["PAT-001", "SET-001"], "modules/04_RECEPTIONIST_PORTAL.md"),
    ("OPD-001", "OPD", ["PAT-001", "SET-001", "REC-001"], "modules/05_OPD.md"),
    ("DOC-001", "Doctor Portal", ["OPD-001"], "modules/06_DOCTOR_PORTAL.md"),
    ("INV-001", "Invoice", ["SET-001", "OPD-001"], "modules/07_INVOICE.md"),
    ("BIL-001", "Billing and Payments", ["INV-001"], "modules/08_BILLING.md"),
    ("IPD-001", "IPD", ["PAT-001", "SET-001", "BIL-001"], "modules/09_IPD.md"),
    ("DIS-001", "Discharge", ["IPD-001", "BIL-001"], "modules/10_DISCHARGE.md"),
    ("PR-001", "Patient Record", ["OPD-001", "DOC-001", "IPD-001", "DIS-001", "BIL-001"], "modules/11_PATIENT_RECORD.md"),
    ("QA-001", "Integration, security and release", [x[0] for x in TASKS[:-0]] if False else ["PR-001"], "modules/12_RELEASE_QA.md"),
]
def load():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"tasks": {t[0]: {"status": "pending", "evidence": "", "updated_at": ""} for t in TASKS}}
def save(data):
    STATE.write_text(json.dumps(data, indent=2), encoding="utf-8")
def ready(task, data):
    return all(data["tasks"].get(dep, {}).get("status") == "done" for dep in task[2])
def main():
    parser = argparse.ArgumentParser(description="Healthcare CRM software factory task queue")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("next")
    for name in ("done", "block", "reset"):
        p = sub.add_parser(name); p.add_argument("task_id")
        if name != "reset":
            p.add_argument("--evidence" if name == "done" else "--reason", required=True)
    args = parser.parse_args()
    data = load()
    if args.cmd == "status":
        for tid, title, deps, prompt in TASKS:
            state = data["tasks"].get(tid, {}).get("status", "pending")
            print(f"{tid:8} {state:10} {title} (depends: {', '.join(deps) or 'none'})")
        done = sum(data["tasks"].get(t[0], {}).get("status") == "done" for t in TASKS)
        print(f"\nProgress: {done}/{len(TASKS)} tasks complete")
    elif args.cmd == "next":
        for task in TASKS:
            state = data["tasks"].get(task[0], {}).get("status", "pending")
            if state in ("pending", "blocked") and ready(task, data):
                prompt_path = ROOT / task[3]
                print(f"TASK: {task[0]} — {task[1]}")
                print(f"PROMPT FILE: {task[3]}")
                print("\n--- COPY THIS TASK TO YOUR CODING AGENT ---\n")
                print(prompt_path.read_text(encoding="utf-8"))
                return
        print("No task is currently ready. Check dependencies or completion status.")
    else:
        task_id = args.task_id
        if task_id not in data["tasks"]:
            raise SystemExit(f"Unknown task ID: {task_id}")
        entry = data["tasks"][task_id]
        entry["updated_at"] = datetime.now(timezone.utc).isoformat()
        if args.cmd == "done":
            task = next(t for t in TASKS if t[0] == task_id)
            if not ready(task, data):
                raise SystemExit("Cannot complete task: dependencies are not marked done.")
            entry.update(status="done", evidence=args.evidence)
        elif args.cmd == "block":
            entry.update(status="blocked", evidence=args.reason)
        else:
            entry.update(status="pending", evidence="")
        save(data)
        print(f"{task_id}: {entry['status']}")
if __name__ == "__main__":
    main()
