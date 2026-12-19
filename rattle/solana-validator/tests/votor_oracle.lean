-- SPDX-License-Identifier: Apache-2.0
-- Lean oracle for the Votor Slice 1 predicates, written from the
-- Alpenglow White Paper v1.1 (2025-07-22): Table 6, Definitions
-- 14-16, Algorithm 2. There is no upstream Lean module for Votor to
-- pin-copy (lean-solana-client's consensus layer is Tower-era), so
-- this model is newly written from the paper, under the fork's
-- Apache-2.0 license. Stake comparisons are cross-multiplied and
-- non-strict, as in Table 6. `main` prints one row per case:
-- function name, inputs, expected output.

namespace Votor

def stakeAtLeast (part total num den : Nat) : Bool :=
  decide (num * total ≤ part * den)

def notarCertified (notar total : Nat) : Bool :=
  stakeAtLeast notar total 3 5

def fastFinalized (notar total : Nat) : Bool :=
  stakeAtLeast notar total 4 5

def notarFallbackCertified (notarOrFallback total : Nat) : Bool :=
  stakeAtLeast notarOrFallback total 3 5

def skipCertified (skipUnion total : Nat) : Bool :=
  stakeAtLeast skipUnion total 3 5

def finalizationCertified (finalVotes total : Nat) : Bool :=
  stakeAtLeast finalVotes total 3 5

def slotFinalized (fastFin notarized finalCert : Bool) : Bool :=
  fastFin || (notarized && finalCert)

def parentReady (windowStart parentCert gapsSkipped : Bool) : Bool :=
  windowStart && parentCert && gapsSkipped

def safeToNotar (voted votedNotarB : Bool) (notarB skipS total : Nat) : Bool :=
  voted && !votedNotarB &&
    (stakeAtLeast notarB total 2 5 ||
      (stakeAtLeast (skipS + notarB) total 3 5 &&
        stakeAtLeast notarB total 1 5))

def safeToSkip (voted votedSkip : Bool) (skipS notarOthers total : Nat) : Bool :=
  voted && !votedSkip && stakeAtLeast (skipS + notarOthers) total 2 5

def tryNotarEligible (voted firstSlot parentReadyFlag
    parentVotedNotarPrev : Bool) : Bool :=
  !voted && ((firstSlot && parentReadyFlag) ||
    (!firstSlot && parentVotedNotarPrev))

def tryFinalEligible (blockNotarized votedNotarB badWindow : Bool) : Bool :=
  blockNotarized && votedNotarB && !badWindow

end Votor

def main : IO Unit := do
  let bools : List Bool := [false, true]
  let parts : List Nat := [0, 1, 2, 19, 20, 39, 40, 59, 60, 79, 80, 99, 100]
  let fracs : List (Nat × Nat) := [(3, 5), (4, 5), (2, 5), (1, 5), (2, 3)]
  for p in parts do
    for (n, d) in fracs do
      IO.println s!"stake_at_least {p} 100 {n} {d} {Votor.stakeAtLeast p 100 n d}"
  for p in [0, 1, 2, 3] do
    IO.println s!"stake_at_least {p} 3 2 3 {Votor.stakeAtLeast p 3 2 3}"
  let sums : List Nat := [0, 19, 20, 39, 40, 59, 60, 79, 80, 100]
  for x in sums do
    IO.println s!"notar_certified {x} 100 {Votor.notarCertified x 100}"
    IO.println s!"fast_finalized {x} 100 {Votor.fastFinalized x 100}"
    IO.println s!"notar_fallback_certified {x} 100 {Votor.notarFallbackCertified x 100}"
    IO.println s!"skip_certified {x} 100 {Votor.skipCertified x 100}"
    IO.println s!"finalization_certified {x} 100 {Votor.finalizationCertified x 100}"
  for f in bools do
    for n in bools do
      for c in bools do
        IO.println s!"slot_finalized {f} {n} {c} {Votor.slotFinalized f n c}"
        IO.println s!"parent_ready {f} {n} {c} {Votor.parentReady f n c}"
        IO.println s!"try_final_eligible {f} {n} {c} {Votor.tryFinalEligible f n c}"
  let notarPairs : List (Nat × Nat) :=
    [(0, 0), (19, 41), (20, 40), (39, 20), (39, 21), (40, 0), (59, 0),
     (60, 0), (80, 0), (100, 0)]
  for v in bools do
    for vb in bools do
      for (nb, ss) in notarPairs do
        IO.println s!"safe_to_notar {v} {vb} {nb} {ss} 100 {Votor.safeToNotar v vb nb ss 100}"
  let skipPairs : List (Nat × Nat) :=
    [(0, 0), (10, 29), (10, 30), (0, 40), (39, 0), (40, 0), (50, 50)]
  for v in bools do
    for vs in bools do
      for (ss, no) in skipPairs do
        IO.println s!"safe_to_skip {v} {vs} {ss} {no} 100 {Votor.safeToSkip v vs ss no 100}"
  for v in bools do
    for fs in bools do
      for pr in bools do
        for pv in bools do
          IO.println s!"try_notar_eligible {v} {fs} {pr} {pv} {Votor.tryNotarEligible v fs pr pv}"
