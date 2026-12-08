"""Compare guide branching with independently labeled company scenarios.

The input is an anonymized export prepared by a human reviewer. This script
does not invent policy labels and does not call an external AI service.
"""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server.app.work_guides import condition_status


def evaluate(templates: list[dict], cases: list[dict]) -> dict:
    by_id = {item["id"]: item for item in templates if item["status"] == "approved"}
    checked = 0
    correct = 0
    false_applicable = 0
    unsupported = 0
    errors = []
    for case in cases:
        if not case.get("reviewer") or not case.get("document_revision"):
            raise ValueError(f"{case.get('id', '<unknown>')}: reviewer and document_revision are required")
        template = by_id.get(case["template_id"])
        if template is None:
            raise ValueError(f"{case['id']}: approved template not found in export")
        labels = {step["id"]: step for step in case["steps"]}
        if len(labels) != len(case["steps"]) or set(labels) != {step["id"] for step in template["steps"]}:
            raise ValueError(f"{case['id']}: every template step needs one independent label")
        for step in template["steps"]:
            label = labels[step["id"]]
            expected = label["expected_status"]
            if expected not in {"todo", "skipped", "needs_input"}:
                raise ValueError(f"{case['id']}: invalid expected_status")
            if type(label.get("source_applies")) is not bool:
                raise ValueError(f"{case['id']}: source_applies must be a human-labeled boolean")
            actual = condition_status(step, case["inputs"])
            checked += 1
            correct += actual == expected
            if actual == "todo" and expected == "skipped":
                false_applicable += 1
            source_applies = label["source_applies"] and step["source"]["available"]
            if actual == "todo" and not source_applies:
                unsupported += 1
            if actual != expected or (actual == "todo" and not source_applies):
                errors.append({"case": case["id"], "step": step["id"], "expected": expected,
                               "actual": actual, "source_applies": source_applies})
    return {"cases": len(cases), "steps_checked": checked, "condition_accuracy": round(correct / checked, 4) if checked else None,
            "false_applicable_steps": false_applicable, "active_steps_without_applicable_source": unsupported, "errors": errors}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--templates", type=Path, required=True, help="Authenticated admin template JSON export")
    parser.add_argument("cases", type=Path, help="Human-labeled JSON file; keep confidential documents out of git")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
    templates = json.loads(args.templates.read_text(encoding="utf-8"))["items"]
    report = evaluate(templates, cases)
    result = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
