"""Reproduce a small, clearly synthetic prepublication change-impact check."""

import json
import time
from pathlib import Path

import httpx

from server.app.change_impact import compare_chunks, rank_question_changes
from server.app.config import settings
from server.app.document_requests import answer_from_change_sources
from server.app.extraction import chunk_sections, extract_text


ROOT = Path(__file__).resolve().parent / "change-impact-demo"
QUESTIONS = [
    ("수도권 숙박비는 얼마인가요?", "100,000원", "120,000원"),
    ("출장비 정산은 언제까지 신청해야 하나요?", "7일", "5일"),
]


def rows(filename: str) -> list[dict]:
    data = (ROOT / filename).read_bytes()
    sections = extract_text(filename, data)
    return [{"index": index, "text": text, "section": section}
            for index, (text, _page, section) in enumerate(
                chunk_sections(sections, settings.chunk_chars, settings.chunk_overlap), start=1)]


def main() -> int:
    started = time.perf_counter()
    analysis = compare_chunks(rows("travel-policy-v1.txt"), rows("travel-policy-v2.txt"))
    checks = []
    with httpx.Client(base_url=settings.ollama_base_url, timeout=180) as client:
        for question, expected_old, expected_new in QUESTIONS:
            relevant = rank_question_changes(question, analysis["changes"])
            before = answer_from_change_sources(client, question, [
                {"index": change["before_index"], "section": change["section"], "text": change["before"]}
                for change in relevant if change["before"] is not None])
            after = answer_from_change_sources(client, question, [
                {"index": change["after_index"], "section": change["section"], "text": change["after"]}
                for change in relevant if change["after"] is not None])
            checks.append({"question": question, "before": before, "after": after,
                           "passed": (before["status"] == "answered" and expected_old in before["answer"]
                                      and after["status"] == "answered" and expected_new in after["answer"])})
    report = {"corpus": "self-authored synthetic TXT pair", "model": settings.chat_model,
              "expected_change_count": 2, "actual_change_count": analysis["total_changes"],
              "changes": analysis["changes"], "questions": checks,
              "passed": analysis["total_changes"] == 2 and all(check["passed"] for check in checks),
              "elapsed_seconds": round(time.perf_counter() - started, 2)}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
