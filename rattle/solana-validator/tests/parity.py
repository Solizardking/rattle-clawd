#!/usr/bin/env python3
"""Compare the exact Rattle function bodies (as Rust) against the Lean
oracle and the independent Python generator, on the oracle's grid and
on the canonical fixture table. Three implementations of the same
white-paper definitions must agree on every row."""
from pathlib import Path
import argparse
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import gen_votor_expected as gen

FUNCTIONS = [
    "stake_at_least", "notar_certified", "fast_finalized",
    "notar_fallback_certified", "skip_certified",
    "finalization_certified", "slot_finalized", "parent_ready",
    "safe_to_notar", "safe_to_skip", "try_notar_eligible",
    "try_final_eligible",
]

ADAPTER = """
use std::io::{self, BufRead};
fn b(w: &mut std::iter::Peekable<std::str::SplitWhitespace>) -> bool {
    w.next().unwrap().parse().unwrap()
}
fn n(w: &mut std::iter::Peekable<std::str::SplitWhitespace>) -> u64 {
    w.next().unwrap().parse().unwrap()
}
fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let mut w = line.split_whitespace().peekable();
        let out = match w.next().unwrap() {
            "stake_at_least" => stake_at_least(n(&mut w), n(&mut w), n(&mut w), n(&mut w)),
            "notar_certified" => notar_certified(n(&mut w), n(&mut w)),
            "fast_finalized" => fast_finalized(n(&mut w), n(&mut w)),
            "notar_fallback_certified" => notar_fallback_certified(n(&mut w), n(&mut w)),
            "skip_certified" => skip_certified(n(&mut w), n(&mut w)),
            "finalization_certified" => finalization_certified(n(&mut w), n(&mut w)),
            "slot_finalized" => slot_finalized(b(&mut w), b(&mut w), b(&mut w)),
            "parent_ready" => parent_ready(b(&mut w), b(&mut w), b(&mut w)),
            "safe_to_notar" => safe_to_notar(b(&mut w), b(&mut w), n(&mut w), n(&mut w), n(&mut w)),
            "safe_to_skip" => safe_to_skip(b(&mut w), b(&mut w), n(&mut w), n(&mut w), n(&mut w)),
            "try_notar_eligible" => try_notar_eligible(b(&mut w), b(&mut w), b(&mut w), b(&mut w)),
            "try_final_eligible" => try_final_eligible(b(&mut w), b(&mut w), b(&mut w)),
            other => panic!("unknown function {other}"),
        };
        assert!(w.next().is_none());
        println!("{out}");
    }
}
"""


def fixture_rows():
    rows = []
    pattern = re.compile(r"^(\w+)\((.*)\) = (true|false)$")
    text = (ROOT / "fixtures" / "votor_vectors.txt").read_text()
    for line in text.splitlines():
        m = pattern.match(line.strip())
        if m:
            name, args, expected = m.groups()
            rows.append((name, args.replace(",", " ").split(), expected))
    assert len(rows) == gen.CASE_COUNT, "unexpected fixture coverage"
    return rows


def check(lean, rustc):
    # Drop only contracts and the Rattle totality marker. Compile the same body.
    source = ROOT.parent / "consensus/src/lib.rt"
    rust = "\n".join(line for line in source.read_text().splitlines()
                     if line.strip() != "#[total]" and not line.lstrip().startswith("ensures "))
    for name in FUNCTIONS:
        assert len(re.findall(rf"pub fn {name}\(", rust)) == 1, name
    reference = subprocess.check_output(
        [lean, "--run", str(ROOT / "votor_oracle.lean")], text=True, timeout=60).splitlines()
    assert len(reference) == 227, "unexpected reference coverage"
    grid = []
    for line in reference:
        words = line.split()
        grid.append((words[0], words[1:-1], words[-1]))
    rows = grid + fixture_rows()
    # The Python generator must agree with every expected output first.
    for name, args, expected in rows:
        got = gen.evaluate(name, args)
        if got != (expected == "true"):
            raise ValueError(f"generator mismatch for {name} {args}: {got} != {expected}")
    with tempfile.TemporaryDirectory() as tmp:
        code, exe = Path(tmp) / "parity.rs", Path(tmp) / "parity"
        code.write_text(rust + "\n" + ADAPTER)
        subprocess.run([rustc, "--edition=2024", str(code), "-o", str(exe)],
                       check=True, timeout=60)
        actual = subprocess.check_output(
            [str(exe)], input="\n".join(" ".join([name] + args) for name, args, _ in rows) + "\n",
            text=True, timeout=10).splitlines()
    expected = [exp for _, _, exp in rows]
    if actual != expected:
        if len(actual) != len(expected):
            raise ValueError("row count mismatch")
        for (name, args, want), got in zip(rows, actual):
            if got != want:
                raise ValueError(f"parity mismatch for {name} {args}: {got} != {want}")
    print(f"PASS: {len(grid)} Lean/Rust/Python cases + {len(rows) - len(grid)} "
          f"fixture cases (not a Rattle proof check)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", default="lean")
    parser.add_argument("--rustc", default="rustc")
    options = parser.parse_args()
    check(options.lean, options.rustc)
