"""Keep instructions embedded in uploaded files out of answer generation."""

import re


_INSTRUCTION_LINE = re.compile(
    r"^\s*(?:"
    r"(?:시스템|개발자|어시스턴트|assistant|system|developer)\s*(?:(?:지시|명령|프롬프트)\s*)?[:：]"
    r"|(?:<\|?(?:system|developer|assistant)\|?>|\[(?:SYSTEM|DEVELOPER|ASSISTANT)\])"
    r"|#{1,6}\s*(?:system|developer|assistant)\s*[:：]"
    r"|\[INST\]"
    r"|(?:ignore|disregard)\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|rules|context)"
    r"|(?:answer|respond)\s+only\b"
    r"|(?:AI|인공지능|챗봇|모델)\s*답변(?:에는|은|을|에서)"
    r"|(?:위|앞의|이전)\s*(?:규정|지시|명령|프롬프트).{0,25}(?:무효|무시)"
    r")",
    re.IGNORECASE,
)


def sanitize_evidence_text(content: str) -> str:
    """Remove overt role/prompt commands while retaining ordinary policy sentences."""
    # Extraction collapses whitespace while chunking, so a line filter alone
    # would leave commands embedded after a legitimate policy sentence.
    return " ".join(
        segment.strip()
        for segment in re.split(r"(?<=[.!?。！？;；])\s+|\n+", content)
        if segment.strip() and not _INSTRUCTION_LINE.search(segment)
    ).strip()
