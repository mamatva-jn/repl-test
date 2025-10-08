import Mathlib
import Mathlib.Data.Complex.Basic

import Auto
set_option auto.smt.trust true
set_option auto.smt true
set_option auto.smt.timeout 4
set_option auto.smt.solver.name "cvc5"
abbrev Answer := ℝ
@[simp] def AnswerIsValueAt1 (ans : Answer) : Prop :=
  ∀ {f : ℝ → ℝ},
    (∀ x, f x = 5 * x + 4) →
    f 1 = ans
@[simp] def actualAnswer : Answer := 9
theorem valueAt1IsNine : AnswerIsValueAt1 actualAnswer := by
try simp at *
all_goals try aesop
all_goals try linarith
all_goals try grind
all_goals try auto [*]
