"""Conservative, source-linked comparison of a published document and a review file."""

import difflib
import re
from collections.abc import Sequence


VALUE = re.compile(r"(?<!\d)(?:20\d{2}[.-]\d{1,2}[.-]\d{1,2}|\d[\d,]*(?:\.\d+)?\s*(?:영업일|개월|시간|만원|원|일|년|%|km))")
MAX_COMPARE_CHUNKS = 400
MAX_CHANGE_ITEMS = 100
MAX_PAIR_COMPARISONS = 1000


def normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def shape(row: dict) -> str:
    section = normalized(row.get("section") or "")
    content = VALUE.sub("<값>", normalized(row["text"]))
    return f"{section} | {content}".casefold()


def values(text: str) -> list[str]:
    return [normalized(match.group()) for match in VALUE.finditer(text)]


def question_terms(text: str) -> set[str]:
    """Korean character n-grams avoid requiring an external tokenizer."""
    terms: set[str] = set()
    for word in re.findall(r"[가-힣a-zA-Z0-9]+", text.casefold()):
        if len(word) < 2:
            continue
        terms.update(word[index:index + size] for size in (2, 3)
                     for index in range(len(word) - size + 1))
    return terms - {"얼마", "무엇", "어떻", "알려", "어떤", "되나", "인가"}


def rank_question_changes(question: str, changes: Sequence[dict], limit: int = 4) -> list[dict]:
    terms = question_terms(question)
    subjects = {
        word for token in re.findall(r"[가-힣]{3,}", question)
        if (word := re.sub(r"(?:은|는|이|가|을|를|에|의|와|과)$", "", token))
        not in {"신청", "기한", "언제까지", "언제인가요", "얼마인가요", "알려주세요", "해주세요"}
        and len(word) >= 2
    }
    ranked = sorted(
        ((len(terms & question_terms(source)) if not subjects or any(word in source for word in subjects) else 0,
          index, change)
         for index, change in enumerate(changes)
         for source in [f"{change.get('section') or ''} {change.get('before') or ''} {change.get('after') or ''}"]),
        key=lambda row: (-row[0], row[1]),
    )
    return [change for score, _, change in ranked if score > 0][:limit]


def compare_chunks(before: Sequence[dict], after: Sequence[dict]) -> dict:
    """Match by heading and numeric-neutral text; ambiguous pairs stay separate."""
    limited_before = list(before[:MAX_COMPARE_CHUNKS])
    limited_after = list(after[:MAX_COMPARE_CHUNKS])
    changes: list[dict] = []
    matched_old: set[int] = set()
    matched_new: set[int] = set()
    pair_limit_hit = False
    before_shapes = [shape(row) for row in limited_before]
    after_shapes = [shape(row) for row in limited_after]
    matcher = difflib.SequenceMatcher(
        None, before_shapes, after_shapes, autojunk=False,
    )

    def add(old_index: int | None, new_index: int | None) -> None:
        old = limited_before[old_index] if old_index is not None else None
        new = limited_after[new_index] if new_index is not None else None
        if old and new and normalized(old["text"]) == normalized(new["text"]):
            return
        old_values = values(old["text"]) if old else []
        new_values = values(new["text"]) if new else []
        if old is None:
            kind = "added"
        elif new is None:
            kind = "removed"
        elif old_values != new_values:
            old_units = [re.sub(r"[\d,.\s-]", "", value) for value in old_values]
            new_units = [re.sub(r"[\d,.\s-]", "", value) for value in new_values]
            kind = "value_changed" if old_units == new_units else "review_required"
        else:
            kind = "wording_changed"
        changes.append({
            "kind": kind, "section": (new or old).get("section"),
            "before": old["text"] if old else None, "after": new["text"] if new else None,
            "before_index": old["index"] if old else None, "after_index": new["index"] if new else None,
            "before_values": old_values, "after_values": new_values,
        })

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for old_index, new_index in zip(range(i1, i2), range(j1, j2)):
                matched_old.add(old_index)
                matched_new.add(new_index)
                add(old_index, new_index)
        elif tag == "replace":
            if (i2 - i1) * (j2 - j1) > MAX_PAIR_COMPARISONS:
                pair_limit_hit = True
                continue
            candidates = sorted(
                ((difflib.SequenceMatcher(None, before_shapes[i], after_shapes[j]).ratio(), i, j)
                 for i in range(i1, i2) for j in range(j1, j2)),
                reverse=True,
            )
            for score, old_index, new_index in candidates:
                if score < 0.72 or old_index in matched_old or new_index in matched_new:
                    continue
                matched_old.add(old_index)
                matched_new.add(new_index)
                add(old_index, new_index)

    for index in range(len(limited_before)):
        if index not in matched_old:
            add(index, None)
    for index in range(len(limited_after)):
        if index not in matched_new:
            add(None, index)
    changes.sort(key=lambda change: (
        change["after_index"] if change["after_index"] is not None else change["before_index"],
        change["before_index"] if change["before_index"] is not None else -1,
    ))
    return {
        "changes": changes[:MAX_CHANGE_ITEMS],
        "truncated": pair_limit_hit or len(before) > MAX_COMPARE_CHUNKS or len(after) > MAX_COMPARE_CHUNKS or len(changes) > MAX_CHANGE_ITEMS,
        "total_changes": len(changes),
    }
