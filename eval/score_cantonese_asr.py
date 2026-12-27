#!/usr/bin/env python3
"""Open evaluation scorer for Hong Kong Cantonese + English code-switching ASR.

Implements the 5 diagnostic metrics documented in WorkPrompt's Cantonese ASR Benchmark:
  https://workprompt.app/en/benchmarks/cantonese-asr/

Metrics:
  1. Mixed CJK-char + English-word Ground-Truth Accuracy (1 - normalized edit distance)
  2. English Code-Switch Recall (case-insensitive Latin term recall)
  3. Colloquial Simplified "系 -> 係" Leak Rate (excluding valid compounds like 系統/關係)
  4. Sentence-Head Loss Count (dropped initial tokens on aligned utterances)
  5. Hygiene Checks: short fragments (<= 5 chars) & n-gram repetition loops
Plus symmetric bigram deduplication (Anti-Pattern #6 reference implementation).

Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple

# Legitimate Traditional Chinese compounds where "系" is orthographically correct.
VALID_XI_COMPOUNDS = (
    "系統",
    "關係",
    "聯繫",
    "聯系",
    "系列",
    "體系",
    "體系",
    "水系",
    "星系",
    "派系",
    "譜系",
    "科系",
    "學系",
    "書系",
    "色系",
    "日系",
    "韓系",
    "歐系",
    "美系",
    "山系",
    "佛系",
    "萌系",
    "語系",
    "根系",
    "世系",
    "直系",
    "旁系",
    "嫡系",
    "父系",
    "母系",
    "維系",
    "維繫",
    "系數",
    "係數",
    "系主任",
    "系所",
    "生態系",
    "座標系",
    "坐標系",
    "太陽系",
    "銀河系",
)

TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:['.-][A-Za-z0-9]+)*|[\u4e00-\u9fff]")
EN_WORD_RE = re.compile(r"[A-Za-z]{2,}(?:['.-][A-Za-z0-9]+)*")
STRIP_PUNCT_RE = re.compile(r"[^\w\u4e00-\u9fff]+")


def tokenize_mixed(text: str) -> List[str]:
    """Tokenize mixed Cantonese/Chinese (per character) + English (per lowercase word)."""
    tokens: List[str] = []
    for tok in TOKEN_RE.findall(text):
        if tok.isascii():
            tokens.append(tok.lower())
        else:
            tokens.append(tok)
    return tokens


def levenshtein_distance(a: Sequence[str], b: Sequence[str]) -> int:
    """Standard O(min(m, n)) space Levenshtein edit distance on token sequences."""
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, tok_a in enumerate(a, start=1):
        curr = [i] + [0] * len(b)
        for j, tok_b in enumerate(b, start=1):
            cost = 0 if tok_a == tok_b else 1
            curr[j] = min(
                prev[j] + 1,      # deletion
                curr[j - 1] + 1,  # insertion
                prev[j - 1] + cost,  # substitution
            )
        prev = curr
    return prev[-1]


def mixed_accuracy(reference: str, hypothesis: str) -> float:
    """Compute ground-truth accuracy in [0.0, 1.0] on mixed CJK-char + EN-word tokens."""
    ref_tokens = tokenize_mixed(reference)
    hyp_tokens = tokenize_mixed(hypothesis)
    if not ref_tokens:
        return 1.0 if not hyp_tokens else 0.0
    dist = levenshtein_distance(ref_tokens, hyp_tokens)
    return max(0.0, 1.0 - dist / len(ref_tokens))


def english_code_switch_recall(reference: str, hypothesis: str) -> Tuple[float, int, int]:
    """Recall of English code-switched terms (multiset intersection / reference count)."""
    ref_en = Counter(w.lower() for w in EN_WORD_RE.findall(reference))
    hyp_en = Counter(w.lower() for w in EN_WORD_RE.findall(hypothesis))
    total = sum(ref_en.values())
    if total == 0:
        return 1.0, 0, 0
    matched = sum(min(cnt, hyp_en[word]) for word, cnt in ref_en.items())
    return matched / total, matched, total


def simplified_xi_leak_stats(text: str) -> Tuple[float, int, int]:
    """Detect colloquial Cantonese '係' leaked as Simplified '系'.

    Returns (leak_rate, leaked_xi_count, total_copula_sites).
    Valid Traditional Chinese compounds containing '系' (e.g. 系統, 關係) are masked out.
    """
    masked = text
    for compound in VALID_XI_COMPOUNDS:
        masked = masked.replace(compound, "□" * len(compound))
    leaked = masked.count("系")
    correct = masked.count("係")
    total = leaked + correct
    if total == 0:
        return 0.0, 0, 0
    return leaked / total, leaked, total


def detect_sentence_head_loss(reference: str, hypothesis: str, head_tokens: int = 2) -> bool:
    """Detect whether the leading tokens of an utterance were clipped by aggressive VAD."""
    ref_t = tokenize_mixed(reference)
    hyp_t = tokenize_mixed(hypothesis)
    if len(ref_t) < head_tokens + 2 or not hyp_t:
        return False
    # Check if hypothesis starts mid-sentence (matching tokens at offset 1..3 of reference)
    # while missing the very first reference token.
    if hyp_t[0] == ref_t[0]:
        return False
    for offset in range(1, min(4, len(ref_t) - 1)):
        window = ref_t[offset : offset + 2]
        if len(hyp_t) >= 2 and hyp_t[:2] == window:
            return True
    return False


def detect_repetition_loops(
    text: str,
    min_ngram: int = 3,
    max_ngram: int = 8,
    min_repeats: int = 3,
) -> int:
    """Count consecutive phrase repetition loops across n-gram lengths [min_ngram..max_ngram]."""
    tokens = tokenize_mixed(text)
    if len(tokens) < min_ngram * min_repeats:
        return 0
    loops = 0
    i = 0
    while i <= len(tokens) - min_ngram * min_repeats:
        matched_span = 0
        for n in range(min_ngram, max_ngram + 1):
            if i + n * min_repeats > len(tokens):
                break
            gram = tuple(tokens[i : i + n])
            repeats = 1
            while (
                i + (repeats + 1) * n <= len(tokens)
                and tuple(tokens[i + repeats * n : i + (repeats + 1) * n]) == gram
            ):
                repeats += 1
            if repeats >= min_repeats:
                matched_span = repeats * n
                break
        if matched_span:
            loops += 1
            i += matched_span
        else:
            i += 1
    return loops


def symmetric_bigram_overlap(a: str, b: str, min_chars: int = 6) -> float:
    """Reference symmetric bigram deduplication guard (Anti-Pattern #6 fix).

    Avoids dividing by min(len(a), len(b)), which causes short commits to swallow
    50-character clauses. Requires >= min_chars on both sides.
    """
    ca = STRIP_PUNCT_RE.sub("", a).lower()
    cb = STRIP_PUNCT_RE.sub("", b).lower()
    if len(ca) < min_chars or len(cb) < min_chars:
        return 0.0
    bg_a = Counter(ca[i : i + 2] for i in range(len(ca) - 1))
    bg_b = Counter(cb[i : i + 2] for i in range(len(cb) - 1))
    inter = sum(min(cnt, bg_b[k]) for k, cnt in bg_a.items())
    denom = sum(bg_a.values()) + sum(bg_b.values())
    return (2.0 * inter / denom) if denom else 0.0


def should_deduplicate_turns(
    prev_text: str,
    prev_end: float,
    curr_text: str,
    curr_start: float,
    threshold: float = 0.72,
    min_chars: int = 6,
) -> bool:
    """Safe turn deduplication requiring BOTH temporal overlap and symmetric bigram similarity."""
    if curr_start >= prev_end:
        return False
    return symmetric_bigram_overlap(prev_text, curr_text, min_chars=min_chars) >= threshold


@dataclass
class EvaluationReport:
    utterances: int
    ground_truth_accuracy_pct: float
    english_code_switch_recall_pct: float
    english_terms_matched: int
    english_terms_total: int
    simplified_xi_leak_pct: float
    leaked_xi_count: int
    total_copula_sites: int
    sentence_head_losses: int
    short_fragments_count: int
    short_fragments_pct: float
    repetition_loops: int


def evaluate_pairs(pairs: Iterable[Tuple[str, str]]) -> EvaluationReport:
    items = list(pairs)
    if not items:
        return EvaluationReport(0, 0.0, 0.0, 0, 0, 0.0, 0, 0, 0, 0, 0.0, 0)

    full_ref = " ".join(ref for ref, _ in items)
    full_hyp = " ".join(hyp for _, hyp in items)

    gt_acc = mixed_accuracy(full_ref, full_hyp) * 100.0
    en_rec, en_m, en_t = english_code_switch_recall(full_ref, full_hyp)
    xi_rate, xi_leaked, xi_total = simplified_xi_leak_stats(full_hyp)
    head_losses = sum(1 for ref, hyp in items if detect_sentence_head_loss(ref, hyp))
    short_frags = sum(1 for _, hyp in items if len(STRIP_PUNCT_RE.sub("", hyp)) <= 5)
    loops = sum(detect_repetition_loops(hyp) for _, hyp in items)

    return EvaluationReport(
        utterances=len(items),
        ground_truth_accuracy_pct=round(gt_acc, 2),
        english_code_switch_recall_pct=round(en_rec * 100.0, 2),
        english_terms_matched=en_m,
        english_terms_total=en_t,
        simplified_xi_leak_pct=round(xi_rate * 100.0, 2),
        leaked_xi_count=xi_leaked,
        total_copula_sites=xi_total,
        sentence_head_losses=head_losses,
        short_fragments_count=short_frags,
        short_fragments_pct=round(short_frags / len(items) * 100.0, 2),
        repetition_loops=loops,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score Cantonese + English code-switching ASR transcripts on 5 diagnostic metrics."
    )
    parser.add_argument(
        "fixture",
        type=Path,
        help="Path to JSON file containing a list of {reference, hypothesis} objects.",
    )
    args = parser.parse_args(argv)
    data = json.loads(args.fixture.read_text(encoding="utf-8"))
    pairs = [(row["reference"], row["hypothesis"]) for row in data]
    report = evaluate_pairs(pairs)
    print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
