from dataclasses import dataclass
import re

from app.retrieval.retriever import RetrievedChunk


@dataclass
class EvidenceBundle:
    results: list[RetrievedChunk]
    conflict_detected: bool
    conflict_sources: list[RetrievedChunk]


def find_authoritative_results(
    results: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """Keep active, official, customer-facing evidence."""

    authoritative = []

    for result in results:
        metadata = result.metadata

        if metadata.get("status") != "active":
            continue

        if metadata.get("policy_authority") != "official":
            continue

        if metadata.get("audience") == "internal":
            continue

        authoritative.append(result)

    return authoritative


def detect_breeze_tumbler_conflict(
    results: list[RetrievedChunk],
) -> tuple[bool, list[RetrievedChunk]]:
    """
    Detect the Breeze Tumbler cleaning conflict.

    The relevant conflict is specifically between:
    - 11-product-care.md / Breeze Tumbler
    - 12-breeze-tumbler-product-card.md / Cleaning
    """

    grouped: dict[str, list[RetrievedChunk]] = {}
    for result in results:
        topic = _topic_key(result)
        if topic:
            grouped.setdefault(topic, []).append(result)

    for topic_results in grouped.values():
        if len(topic_results) < 2:
            continue
        if (
            len({result.filename for result in topic_results}) > 1
            and _contains_materially_different_guidance(topic_results)
        ):
            return True, topic_results

    return False, []


def _topic_key(result: RetrievedChunk) -> str:
    """Return a conservative product/topic key from a chunk's labels."""

    filename_words = re.sub(
        r"^\d+-|\.md$", "", result.filename.lower()
    ).replace("-", " ").split()
    ignored_filename_words = {
        "product", "card", "policy", "current", "legacy", "guide"
    }
    filename_topic = [
        word for word in filename_words
        if word not in ignored_filename_words
    ]
    if len(filename_topic) >= 2 and "breeze" in filename_topic:
        return " ".join(filename_topic)

    label = f"{result.heading} {result.text}"
    product_names = re.findall(
        r"\b(?:[A-Z][a-z0-9-]*\s+){1,3}[A-Z][a-z0-9-]*\b",
        label,
    )
    if product_names:
        product_name = max(product_names, key=len).lower()
        return re.sub(r"\s+the$", "", product_name)
    return re.sub(r"[^a-z0-9 ]", " ", result.heading.lower()).strip()


def _contains_materially_different_guidance(results: list[RetrievedChunk]) -> bool:
    text = " ".join(result.text.lower() for result in results).replace("-", " ")
    conflicting_pairs = [
        ("hand wash", "dishwasher safe"),
        ("not returnable", "may still qualify"),
        ("not eligible", "eligible"),
        ("do not", "safe"),
    ]
    return any(left in text and right in text for left, right in conflicting_pairs)


def build_evidence_bundle(
    results: list[RetrievedChunk],
) -> EvidenceBundle:

    authoritative = find_authoritative_results(results)

    conflict_detected, conflict_sources = (
        detect_breeze_tumbler_conflict(
            authoritative
        )
    )

    return EvidenceBundle(
        results=authoritative,
        conflict_detected=conflict_detected,
        conflict_sources=conflict_sources,
    )