#!/usr/bin/env python3
"""Independent Python implementation of the Votor Slice 1 predicates.

Written from the Alpenglow White Paper v1.1 (2025-07-22) — Table 6,
Definitions 14-16, Algorithm 2 — not from the code under test. It
asserts the hand-computed boundary expectations in CASES (total stake
100, every threshold at and one below it) against its own definitions
and only then emits the canonical case table
``fixtures/votor_vectors.txt`` plus ``fixtures/SHA256SUMS`` and
``fixtures/MANIFEST.txt``. This mirrors the gen_tower_expected.py
precedent in lean-solana-client, whose generator asserts its expected
decision codes the same way.

Usage:
    python3 gen_votor_expected.py           assert + regenerate fixtures
    python3 gen_votor_expected.py --check   read-only digest check:
                                            0 match, 1 mismatch, 2 error
"""
from pathlib import Path
import hashlib
import sys

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "fixtures"


# -- Definitions, from the white paper ------------------------------------
# Cross-multiplied, non-strict (Table 6 uses >=):
# part/total >= num/den  <=>  part*den >= num*total.

def stake_at_least(part, total, num, den):
    return part * den >= num * total


def notar_certified(notar, total):
    return stake_at_least(notar, total, 3, 5)


def fast_finalized(notar, total):
    return stake_at_least(notar, total, 4, 5)


def notar_fallback_certified(notar_or_fallback, total):
    return stake_at_least(notar_or_fallback, total, 3, 5)


def skip_certified(skip_union, total):
    return stake_at_least(skip_union, total, 3, 5)


def finalization_certified(final_votes, total):
    return stake_at_least(final_votes, total, 3, 5)


def slot_finalized(fast_fin, notarized, final_cert):
    # Definition 14: fast path, or notarization + finalization certs.
    return fast_fin or (notarized and final_cert)


def parent_ready(window_start, parent_cert, gaps_skipped):
    # Definition 15.
    return window_start and parent_cert and gaps_skipped


def safe_to_notar(voted, voted_notar_b, notar_b, skip_s, total):
    # Definition 16.
    if not voted or voted_notar_b:
        return False
    return (stake_at_least(notar_b, total, 2, 5)
            or (stake_at_least(skip_s + notar_b, total, 3, 5)
                and stake_at_least(notar_b, total, 1, 5)))


def safe_to_skip(voted, voted_skip, skip_s, notar_others, total):
    # Definition 16; notar_others = sum of notar(b) - max notar(b),
    # precomputed by the Pool adapter.
    return (voted and not voted_skip
            and stake_at_least(skip_s + notar_others, total, 2, 5))


def try_notar_eligible(voted, first_slot, parent_ready_flag,
                       parent_voted_notar_prev):
    # Algorithm 2, tryNotar.
    if voted:
        return False
    return parent_ready_flag if first_slot else parent_voted_notar_prev


def try_final_eligible(block_notarized, voted_notar_b, bad_window):
    # Algorithm 2, tryFinal.
    return block_notarized and voted_notar_b and not bad_window


# name -> (argument kinds, function); kinds: n = natural, b = bool.
FUNCTIONS = {
    "stake_at_least": ("nnnn", stake_at_least),
    "notar_certified": ("nn", notar_certified),
    "fast_finalized": ("nn", fast_finalized),
    "notar_fallback_certified": ("nn", notar_fallback_certified),
    "skip_certified": ("nn", skip_certified),
    "finalization_certified": ("nn", finalization_certified),
    "slot_finalized": ("bbb", slot_finalized),
    "parent_ready": ("bbb", parent_ready),
    "safe_to_notar": ("bbnnn", safe_to_notar),
    "safe_to_skip": ("bbnnn", safe_to_skip),
    "try_notar_eligible": ("bbbb", try_notar_eligible),
    "try_final_eligible": ("bbb", try_final_eligible),
}


def parse_args(kinds, tokens):
    assert len(tokens) == len(kinds), "arity mismatch"
    out = []
    for kind, tok in zip(kinds, tokens):
        if kind == "n":
            out.append(int(tok))
        else:
            assert tok in ("true", "false"), f"bad bool token {tok!r}"
            out.append(tok == "true")
    return out


def evaluate(name, tokens):
    kinds, fn = FUNCTIONS[name]
    return fn(*parse_args(kinds, tokens))


# -- Hand-computed boundary expectations -----------------------------------
# Total stake is 100 in every stake case, so percentages read directly.
# Each expected value was computed by hand from the cited definition
# before this generator was written; the generator must reproduce all
# of them before it may emit the table.

SECTIONS = [
    ("## stake_at_least(part, total, num, den)", "stake_at_least", [
        ((60, 100, 3, 5), True),
        ((59, 100, 3, 5), False),
        ((80, 100, 4, 5), True),
        ((79, 100, 4, 5), False),
        ((2, 3, 2, 3), True),
        ((0, 100, 3, 5), False),
    ]),
    ("## notar_certified(notar, total) — Table 6: NotarVote >= 60%",
     "notar_certified", [
        ((60, 100), True),
        ((59, 100), False),
        ((80, 100), True),
        ((100, 100), True),
    ]),
    ("## fast_finalized(notar, total) — Table 6: NotarVote >= 80%",
     "fast_finalized", [
        ((80, 100), True),
        ((79, 100), False),
        ((60, 100), False),
    ]),
    ("## notar_fallback_certified(union, total) — Table 6: Notar or "
     "NotarFallback >= 60%\n"
     "## (union sum is deduplicated per node, Definition 12)",
     "notar_fallback_certified", [
        ((60, 100), True),
        ((59, 100), False),
        ((80, 100), True),
    ]),
    ("## skip_certified(union, total) — Table 6: Skip or SkipFallback "
     ">= 60%", "skip_certified", [
        ((60, 100), True),
        ((59, 100), False),
        ((100, 100), True),
    ]),
    ("## finalization_certified(final_votes, total) — Table 6: "
     "FinalVote >= 60%", "finalization_certified", [
        ((60, 100), True),
        ((59, 100), False),
        ((100, 100), True),
    ]),
    ("## slot_finalized(fast_fin, notarized, final_cert) — "
     "Definition 14", "slot_finalized", [
        ((True, False, False), True),
        ((True, True, True), True),
        ((False, True, True), True),
        ((False, True, False), False),
        ((False, False, True), False),
        ((False, False, False), False),
    ]),
    ("## parent_ready(window_start, parent_cert, gaps_skipped) — "
     "Definition 15", "parent_ready", [
        ((True, True, True), True),
        ((True, True, False), False),
        ((True, False, True), False),
        ((False, True, True), False),
    ]),
    ("## safe_to_notar(voted, voted_notar_b, notar_b, skip_s, total) — "
     "Definition 16\n"
     "## condition: voted and not voted_notar_b and\n"
     "##   ( notar_b >= 40% or ( skip_s + notar_b >= 60% and "
     "notar_b >= 20% ) )", "safe_to_notar", [
        ((True, False, 40, 0, 100), True),
        ((True, False, 39, 21, 100), True),
        ((True, False, 20, 40, 100), True),
        ((True, False, 19, 41, 100), False),
        ((True, False, 39, 20, 100), False),
        ((True, False, 100, 0, 100), True),
        ((False, False, 80, 0, 100), False),
        ((True, True, 80, 0, 100), False),
    ]),
    ("## safe_to_skip(voted, voted_skip, skip_s, notar_others, total) "
     "— Definition 16\n"
     "## notar_others = (sum of notar(b) over all blocks b) - max_b "
     "notar(b),\n"
     "## precomputed by the Pool adapter.\n"
     "## condition: voted and not voted_skip and ( skip_s + "
     "notar_others >= 40% )", "safe_to_skip", [
        ((True, False, 10, 30, 100), True),
        ((True, False, 10, 29, 100), False),
        ((True, False, 0, 40, 100), True),
        ((False, False, 50, 50, 100), False),
        ((True, True, 50, 50, 100), False),
    ]),
    ("## try_notar_eligible(voted, first_slot, parent_ready, "
     "parent_voted_notar_prev)\n"
     "## — Algorithm 2, tryNotar", "try_notar_eligible", [
        ((False, True, True, False), True),
        ((False, True, True, True), True),
        ((False, True, False, True), False),
        ((False, False, False, True), True),
        ((False, False, True, False), False),
        ((True, False, False, True), False),
    ]),
    ("## try_final_eligible(block_notarized, voted_notar_b, bad_window)\n"
     "## — Algorithm 2, tryFinal", "try_final_eligible", [
        ((True, True, False), True),
        ((True, True, True), False),
        ((True, False, False), False),
        ((False, True, False), False),
    ]),
]

CASE_COUNT = sum(len(cases) for _, _, cases in SECTIONS)

HEADER = """\
# Votor Slice 1 — canonical case table (spec-derived)
#
# GENERATED by tests/gen_votor_expected.py — do not edit by hand.
# Every expected output was hand-computed from the Alpenglow White
# Paper v1.1 (2025-07-22): Table 6 (certificates), Definition 14
# (finalization), Definition 15 (ParentReady), Definition 16
# (fallback events), Algorithm 2 (tryNotar / tryFinal). The generator
# is an independent Python implementation of the same definitions and
# asserts these boundary expectations before emitting (the
# gen_tower_expected.py precedent in lean-solana-client). No expected
# output was produced by running the code under test.
#
# Total stake is 100 units in every stake case, so percentages read
# directly. Stake comparisons are cross-multiplied and NON-STRICT
# (Table 6 uses >=): part/total >= num/den  <=>  part*den >= num*total.
#
# Format: function(argument, ...) = expected
"""


def fmt(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def render_table():
    chunks = [HEADER.rstrip("\n")]
    for header, name, cases in SECTIONS:
        lines = [header]
        for args, expected in cases:
            lines.append(
                f"{name}({', '.join(fmt(a) for a in args)}) = "
                f"{fmt(expected)}")
        chunks.append("\n".join(lines))
    return "\n\n".join(chunks) + "\n"


def assert_expectations():
    for _, name, cases in SECTIONS:
        _, fn = FUNCTIONS[name]
        for args, expected in cases:
            got = fn(*args)
            assert got == expected, (
                f"generator disagrees with hand-computed expectation: "
                f"{name}{args}: {got} != {expected}")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


DIGESTED = ["README.md", "votor_vectors.txt"]

MANIFEST = """\
Votor Slice 1 fixtures — manifest

Generator:  tests/gen_votor_expected.py (independent Python
            implementation of the Alpenglow White Paper v1.1
            definitions; asserts the hand-computed boundary
            expectations in its CASES table before emitting)
Spec pins:  Alpenglow White Paper v1.1 (2025-07-22), Table 6,
            Definitions 12-16, Definition 18, Algorithms 1-2;
            corroborated by SIMD-0326 @ ae7b00f
Cases:      {count} boundary cases, total stake 100, every threshold
            at and one below it
Regenerate: python3 tests/gen_votor_expected.py
Check:      python3 tests/gen_votor_expected.py --check
            (read-only; exit 0 match, 1 mismatch, 2 error)
Files:      votor_vectors.txt — canonical case table (generated)
            README.md — provenance and claim ceiling
            SHA256SUMS — sha256 of the two files above
            MANIFEST.txt — this file
"""


def generate():
    assert_expectations()
    FIXTURES.mkdir(parents=True, exist_ok=True)
    (FIXTURES / "votor_vectors.txt").write_text(render_table())
    (FIXTURES / "MANIFEST.txt").write_text(
        MANIFEST.format(count=CASE_COUNT))
    sums = "".join(
        f"{sha256(FIXTURES / name)}  {name}\n" for name in DIGESTED)
    (FIXTURES / "SHA256SUMS").write_text(sums)
    print(f"PASS: {CASE_COUNT} hand-computed cases asserted; "
          f"fixtures regenerated")


def check():
    try:
        entries = []
        for line in (FIXTURES / "SHA256SUMS").read_text().splitlines():
            if not line.strip():
                continue
            digest, name = line.split(None, 1)
            entries.append((digest.strip(), name.strip()))
    except OSError as exc:
        print(f"error: cannot read SHA256SUMS: {exc}")
        return 2
    for digest, name in entries:
        try:
            actual = sha256(FIXTURES / name)
        except OSError as exc:
            print(f"error: cannot read {name}: {exc}")
            return 2
        if actual != digest:
            print(f"mismatch: {name}")
            return 1
    print(f"PASS: {len(entries)} fixture digests match")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        sys.exit(check())
    if len(sys.argv) > 1:
        print(__doc__)
        sys.exit(2)
    generate()
