"""Verify a restored isolated test project using a synthetic account."""

import argparse
from pathlib import Path
from urllib.parse import urlsplit

import httpx


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "web" / "public" / "demo-documents" / "EXP-01.txt"
INJECTION_SAMPLE = ROOT / "evaluation" / "challenge" / "injection_boundary_v17" / "docs" / "SEC-17.txt"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--base-url", default="http://127.0.0.1:8083")
    args = parser.parse_args()
    parsed = urlsplit(args.base_url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise SystemExit("Verification requires a loopback HTTP URL")
    if not args.email.endswith("@example.invalid"):
        raise SystemExit("Verification accepts only a synthetic .invalid account")
    with httpx.Client(base_url=args.base_url, headers={"Origin": "https://docs.example.invalid"}, timeout=180) as client:
        login = client.post("/api/auth/login", json={
            "email": args.email, "password": "isolated-test-password-12345",
        })
        login.raise_for_status()
        client.headers["Cookie"] = login.headers["set-cookie"].split(";", 1)[0]
        documents = client.get("/api/documents")
        documents.raise_for_status()
        sample = next((item for item in documents.json() if item["filename"] == "EXP-01.txt"), None)
        if sample is None:
            raise AssertionError("Restored account is missing its uploaded document")
        original = client.get(f"/api/documents/{sample['id']}/file")
        original.raise_for_status()
        if original.content != SAMPLE.read_bytes():
            raise AssertionError("Restored original file does not match")
        search = client.post("/api/search", json={
            "query": "출장 비용은 언제까지 정산하나요?", "mode": "hybrid",
        })
        search.raise_for_status()
        if not any(row["document_id"] == sample["id"] for row in search.json()["results"]):
            raise AssertionError("Restored pgvector search did not find the document")
        requests = client.get("/api/document-requests")
        requests.raise_for_status()
        own_request = next((item for item in requests.json() if item["filename"] == INJECTION_SAMPLE.name), None)
        if own_request is None:
            raise AssertionError("Restored employee request history is missing")
        staged_file = client.get(f"/api/document-requests/{own_request['id']}/file")
        staged_file.raise_for_status()
        if staged_file.content != INJECTION_SAMPLE.read_bytes():
            raise AssertionError("Restored staged request file does not match")
        print("PASS: restored account, published document, original bytes, pgvector index, request history and staged file")


if __name__ == "__main__":
    main()
