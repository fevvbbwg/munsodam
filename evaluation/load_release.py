"""Bounded multi-user release check using only synthetic documents and identities."""

import argparse
import math
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import httpx

from smoke_release import SAMPLE, create_invite, expect, publish_request, signup


QUESTION = "출장 비용은 언제까지 정산하나요?"


def percentile(values: list[float], percentage: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * percentage) - 1)]


def exercise_member(base_url: str, origin: str, project: str, env_file: str, index: int) -> tuple[float, float]:
    email = f"load-{index}-{uuid.uuid4().hex}@example.invalid"
    with httpx.Client(base_url=base_url, headers={"Origin": origin}, timeout=180) as client:
        signup(client, email, create_invite(email, project, env_file=env_file))
        started = time.perf_counter()
        results = expect(client.post("/api/search", json={"query": QUESTION, "mode": "hybrid"}), 200)["results"]
        search_seconds = time.perf_counter() - started
        if not any(row["filename"] == "EXP-01.txt" for row in results):
            raise AssertionError(f"Member {index}: search missed the document")
        started = time.perf_counter()
        answer = expect(client.post("/api/chat", json={"query": QUESTION}), 200)
        answer_seconds = time.perf_counter() - started
        if answer["abstained"] or "7일" not in answer["answer"] or not answer["sources"]:
            raise AssertionError(f"Member {index}: answer or citation failed")
        return search_seconds, answer_seconds


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8088")
    parser.add_argument("--origin", default="https://docs.example.invalid")
    parser.add_argument("--project", default="munsodam-load-smoke")
    parser.add_argument("--env-file", default=".env.release.example")
    parser.add_argument("--users", type=int, default=5)
    args = parser.parse_args()
    base, origin = urlsplit(args.base_url), urlsplit(args.origin)
    if base.scheme != "http" or base.hostname not in {"localhost", "127.0.0.1"}:
        parser.error("Load check requires a loopback HTTP URL")
    if origin.scheme != "https" or not origin.hostname or not origin.hostname.endswith(".invalid"):
        parser.error("Load check requires an HTTPS .invalid Origin")
    if not 1 <= args.users <= 10:
        parser.error("--users must be between 1 and 10")

    admin_email = f"load-admin-{uuid.uuid4().hex}@example.invalid"
    with httpx.Client(base_url=args.base_url, headers={"Origin": args.origin}, timeout=180) as admin:
        signup(admin, admin_email, create_invite(admin_email, args.project, "admin", args.env_file))
        publish_request(admin, admin, filename="EXP-01.txt", content=SAMPLE.read_bytes(), title="출장비 정산 지침")
        with ThreadPoolExecutor(max_workers=args.users) as pool:
            durations = list(pool.map(
                lambda index: exercise_member(args.base_url, args.origin, args.project, args.env_file, index),
                range(args.users),
            ))
        searches, answers = [item[0] for item in durations], [item[1] for item in durations]
        print(f"PASS: {args.users} members, {args.users} concurrent searches and answers, zero errors")
        print(f"search p50={percentile(searches, .5):.2f}s p95={percentile(searches, .95):.2f}s")
        print(f"answer p50={percentile(answers, .5):.2f}s p95={percentile(answers, .95):.2f}s")


if __name__ == "__main__":
    main()
