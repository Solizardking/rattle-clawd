# Solana validator on Rattle: slice 1 — Votor consensus core

Status: scaffold. Nothing in this directory has been built or run
yet: the parity harness and the bazel target below are stated for
the first execution on a machine with Lean, Rust and the Rattle
bootstrap, and every result claimed for this slice before then is
unverified. The contracts are candidates pending the native Rattle
build. Do not use this port to make production consensus decisions
yet.

This directory starts a staged port of the pure vote-decision core of
a Solana validator client, in the existing Rattle fork. It does not
replace Agave or any running validator. No network, clocks, wallets,
credentials, signing or broadcasts are involved: every function here
is a pure predicate over stake sums and per-slot state flags supplied
by the host.

## Ported: Votor certificate, event and eligibility predicates

The functions in `consensus/src/lib.rt` are the decision predicates
of Alpenglow's voting component Votor (the TowerBFT successor),
restricted to what is a pure function of (aggregated stake sums, total
stake, slot state flags):

- Table 6 certificate thresholds: notarization ≥ 60%, fast
  finalization ≥ 80%, notar-fallback ≥ 60%, skip ≥ 60%, finalization
  ≥ 60% — note **≥**: the white paper's conditions are non-strict,
  unlike Tower's strict `>` stake checks in the Lean client.
- Definition 14 finalization composition (fast path, or notarization
  + finalization certificates).
- Definition 15 `ParentReady` and Definition 16 `SafeToNotar` /
  `SafeToSkip` event conditions.
- Algorithm 2 `tryNotar` / `tryFinal` eligibility conditions.

Stake inputs are aggregated and deduplicated by the caller's Pool
(Definition 12: a node's stake counts once per slot) and pre-scaled
so cross-multiplied products stay far below 2^64 — the same caller
obligation the Lean client's Tower code documents (its driver uses
units of 1,000,000 lamports). The pure functions do not enforce
either property; a caller that double-counts stake or skips the
scaling gets wrong answers from correct functions.

References: Alpenglow White Paper v1.1 (2025-07-22), Tables 5–6,
§2.5 Definitions 12–16, §2.6 Definition 18 and Algorithms 1–2;
SIMD-0326 (solana-foundation/solana-improvement-documents,
`proposals/0326-alpenglow.md` @ ae7b00f), §§Voting/Certificates/
Finality. Port pattern and arithmetic discipline follow
Solizardking/lean-solana-client @ e8f28592 (`prog/solana/tower.lean`,
`prog/solana/main_vote.lean`) and this fork's `rattle/solanaos/`
slices. Newly written port code follows the Rattle fork's Apache-2.0
license.

From the repository root, using Lean 4.36.0 and Rust:

```sh
python3 rattle/solana-validator/tests/parity.py
```

The harness compiles the Rattle function bodies as Rust, removing
only their contracts and totality markers, and compares outputs
against a Lean oracle written from the white paper
(`tests/votor_oracle.lean`), cross-checked against the spec-derived
Python generator (`tests/gen_votor_expected.py`) and the canonical
case table (`tests/fixtures/`). This is not a check of the Rattle
binary or its proof obligations.

Once the fork's documented Rattle bootstrap succeeds, run from
`rattle/`:

```sh
bazel build //solana-validator/consensus:consensus
```

## Migration order

1. Close the native build/proof gate for this slice. Then port the
   Pool bookkeeping that produces the aggregated sums (Definition 12
   storage limits, certificate generation/broadcast bookkeeping of
   Definition 13) as host-side state with the predicates above as its
   decision core.
2. Port the Algorithm 1 event loop and `trySkipWindow` iteration on
   top of the eligibility predicates, with timeouts (Definition 17)
   kept in the host clock adapter.
3. Keep networking (vote/certificate transport), Blokstor, Rotor and
   repair in adapters until their interfaces and failure semantics
   are independently checked. Block production, execution/replay and
   deployment remain out of scope for this slice.
