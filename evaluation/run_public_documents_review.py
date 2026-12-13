"""Small, repeatable smoke review using public help articles and a temporary API.

This is not an independent accuracy benchmark. Results require manual review;
the downloaded articles are not committed and may change over time.
"""
import hashlib
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

import httpx
from lxml import html

from run_evaluation import check_readiness, isolated_api, request_json, upload_document

CASES = [
    ("retention", "https://help.openai.com/en/articles/8983778-chat-and-file-retention-policies-in-chatgpt", [
        "How does archiving affect the retention period of a chat?",
        "When is a deleted chat scheduled for permanent deletion, and what exceptions apply?",
        "What exact monthly subscription price is specified in this document?",
    ]),
    ("export", "https://help.openai.com/en/articles/7260999-how-do-i-export-my-chatgpt-history-and-data", [
        "How long is the data export download link valid?",
        "How can I request my data from ChatGPT settings?",
        "What is the exact monthly subscription price stated in this article?",
    ]),
    ("temporary", "https://help.openai.com/en/articles/8914046-temporary-chat-in-chatgpt", [
        "Does a temporary chat appear in chat history or improve models?",
        "What happens if I save a temporary chat?",
        "What exact monthly subscription price does this article state?",
    ]),
]


def main():
    reports = []
    with isolated_api() as base:
        check_readiness(base)
        request_json(base + "/api/auth/register", {
            "display_name": "Public document review", "email": "review@example.invalid",
            "password": secrets.token_urlsafe(24),
        })
        for name, url, questions in CASES:
            response = httpx.get(url, follow_redirects=True, timeout=30)
            response.raise_for_status()
            articles = html.fromstring(response.content).xpath("//article")
            if len(articles) != 1:
                raise RuntimeError(f"Cannot identify article: {url}")
            text = "\n".join(part.strip() for part in articles[0].itertext() if part.strip())
            data = text.encode("utf-8")
            document = upload_document(base, name + ".txt", data)
            if document.get("status") != "completed":
                raise RuntimeError(f"Document extraction failed: {name}")
            if document.get("index_status") != "ready":
                document = request_json(base + "/api/documents/" + document["id"] + "/index", {})
            if document.get("index_status") != "ready":
                raise RuntimeError(f"Document indexing failed: {name}")
            published = request_json(base + "/api/admin/legacy-documents/" + document["id"] + "/publish", {
                "confirm_reviewed": True, "title": name, "category": "업무 운영", "subcategory": "협업 절차",
            })
            if published.get("publication_status") != "published":
                raise RuntimeError(f"Document publication failed: {name}")
            answers = []
            for question in questions:
                result = request_json(base + "/api/chat", {"query": question, "document_id": document["id"]})
                answers.append({"question": question, "answer": result.get("answer"),
                                "abstained": result.get("abstained"), "reason": result.get("reason"),
                                "source_count": len(result.get("sources", []))})
                print(f"{name}: {len(answers)}/{len(questions)}", flush=True)
            reports.append({"name": name, "url": url, "sha256": hashlib.sha256(data).hexdigest(), "answers": answers})
    out = Path(__file__).resolve().parent / "results" / "public_documents_review_latest.json"
    out.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(), "documents": reports},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Report: {out}")


if __name__ == "__main__":
    main()
