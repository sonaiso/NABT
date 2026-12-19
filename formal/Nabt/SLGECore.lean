import Std

/-!
SLGE-AR Core v0.1: an explicitly tokenized, finite-control language.

This module proves parser completeness for the token algebra declared here,
and semantic preservation from parsed programs to a structured execution graph.
The tokenizer from UTF-8 source text, unbounded loops, and unrestricted Arabic
natural-language understanding are intentionally outside this theorem.
-/
namespace Nabt.SLGECore

inductive Expr where
  | nat : Nat → Expr
  | add : Expr → Expr → Expr
  | less : Expr → Expr → Expr
  deriving DecidableEq, Repr

inductive Stmt where
  | skip
  | assign : String → Expr → Stmt
  | branch : Expr → Stmt → Stmt → Stmt
  | boundedLoop : Nat → Stmt → Stmt
  deriving DecidableEq, Repr

inductive Tok where
  | num : Nat → Tok
  | ident : String → Tok
  | plus | less | assign | equals | semi | ifThen | thenDo | elseDo
  | repeatFor | times | skip
  deriving DecidableEq, Repr

def exprTokens : Expr → List Tok
  | .nat n => [.num n]
  | .add a b => .plus :: exprTokens a ++ exprTokens b
  | .less a b => .less :: exprTokens a ++ exprTokens b

def stmtTokens : Stmt → List Tok
  | .skip => [.skip]
  | .assign x e => .assign :: .ident x :: .equals :: exprTokens e ++ [.semi]
  | .branch c yes no => .ifThen :: exprTokens c ++ .thenDo :: stmtTokens yes ++ .elseDo :: stmtTokens no
  | .boundedLoop n body => .repeatFor :: .num n :: .times :: stmtTokens body

def exprSize : Expr → Nat
  | .nat _ => 0
  | .add a b => exprSize a + exprSize b + 1
  | .less a b => exprSize a + exprSize b + 1

def stmtSize : Stmt → Nat
  | .skip => 0
  | .assign _ e => exprSize e + 1
  | .branch c yes no => exprSize c + stmtSize yes + stmtSize no + 1
  | .boundedLoop _ body => stmtSize body + 1

def parseExpr : Nat → List Tok → Option (Expr × List Tok)
  | 0, _ => none
  | fuel + 1, .num n :: rest => some (.nat n, rest)
  | fuel + 1, .plus :: rest => do
      let (a, rest') ← parseExpr fuel rest
      let (b, rest'') ← parseExpr fuel rest'
      pure (.add a b, rest'')
  | fuel + 1, .less :: rest => do
      let (a, rest') ← parseExpr fuel rest
      let (b, rest'') ← parseExpr fuel rest'
      pure (.less a b, rest'')
  | _, _ => none

def parseStmt : Nat → List Tok → Option (Stmt × List Tok)
  | 0, _ => none
  | fuel + 1, .skip :: rest => some (.skip, rest)
  | fuel + 1, .assign :: .ident x :: .equals :: rest => do
      let (e, rest') ← parseExpr fuel rest
      match rest' with
      | .semi :: tail => some (.assign x e, tail)
      | _ => none
  | fuel + 1, .ifThen :: rest => do
      let (c, rest') ← parseExpr fuel rest
      match rest' with
      | .thenDo :: bodyTokens => do
          let (yes, rest'') ← parseStmt fuel bodyTokens
          match rest'' with
          | .elseDo :: rest''' => do
              let (no, rest'''') ← parseStmt fuel rest'''
              pure (.branch c yes no, rest'''')
          | _ => none
      | _ => none
  | fuel + 1, .repeatFor :: .num n :: .times :: rest => do
      let (body, rest') ← parseStmt fuel rest
      pure (.boundedLoop n body, rest')
  | _, _ => none

def parseProgram (tokens : List Tok) : Option Stmt := do
  let (program, rest) ← parseStmt (tokens.length + 1) tokens
  if rest.isEmpty then pure program else none

theorem parseExpr_complete_aux (e : Expr) : ∀ fuel suffix, exprSize e ≤ fuel →
    parseExpr (fuel + 1) (exprTokens e ++ suffix) = some (e, suffix) := by
  induction e with
  | nat n => intro fuel suffix _; rfl
  | add a b iha ihb =>
      intro fuel suffix h
      cases fuel with
      | zero => simp only [exprSize] at h; omega
      | succ k =>
          simp only [exprTokens, List.cons_append, parseExpr]
          rw [List.append_assoc]
          rw [iha k (exprTokens b ++ suffix) (by simp only [exprSize] at h; omega)]
          simp
          rw [ihb k suffix (by simp only [exprSize] at h; omega)]
          simp
  | less a b iha ihb =>
      intro fuel suffix h
      cases fuel with
      | zero => simp only [exprSize] at h; omega
      | succ k =>
          simp only [exprTokens, List.cons_append, parseExpr]
          rw [List.append_assoc]
          rw [iha k (exprTokens b ++ suffix) (by simp only [exprSize] at h; omega)]
          simp
          rw [ihb k suffix (by simp only [exprSize] at h; omega)]
          simp

theorem parseExpr_complete (e : Expr) :
    parseExpr (exprSize e + 1) (exprTokens e) = some (e, []) :=
  by simpa [List.append_nil] using parseExpr_complete_aux e (exprSize e) [] (Nat.le_refl _)

theorem parseStmt_complete_aux (s : Stmt) : ∀ fuel suffix, stmtSize s ≤ fuel →
    parseStmt (fuel + 1) (stmtTokens s ++ suffix) = some (s, suffix) := by
  induction s with
  | skip => intro fuel suffix _; rfl
  | assign x e =>
      intro fuel suffix h
      cases fuel with
      | zero => simp only [stmtSize] at h; omega
      | succ k =>
          simp only [stmtTokens, List.cons_append, parseStmt]
          rw [List.append_assoc]
          rw [parseExpr_complete_aux e k ([Tok.semi] ++ suffix)
            (by simp only [stmtSize] at h; omega)]
          simp
  | branch c yes no ihyes ihno =>
      intro fuel suffix h
      cases fuel with
      | zero => simp only [stmtSize] at h; omega
      | succ k =>
          simp only [stmtTokens, List.cons_append, parseStmt]
          have hc := parseExpr_complete_aux c k
            (Tok.thenDo :: (stmtTokens yes ++ Tok.elseDo :: stmtTokens no ++ suffix))
            (by simp only [stmtSize] at h; omega)
          have hc' : parseExpr (k + 1)
              (exprTokens c ++ Tok.thenDo :: stmtTokens yes ++ Tok.elseDo :: stmtTokens no ++ suffix) =
              some (c, Tok.thenDo :: (stmtTokens yes ++ Tok.elseDo :: stmtTokens no ++ suffix)) := by
            simpa [List.append_assoc] using hc
          rw [hc']
          simp
          rw [ihyes k (Tok.elseDo :: (stmtTokens no ++ suffix))
            (by simp only [stmtSize] at h; omega)]
          simp
          rw [ihno k suffix (by simp only [stmtSize] at h; omega)]
          simp
  | boundedLoop n body ih =>
      intro fuel suffix h
      cases fuel with
      | zero => simp only [stmtSize] at h; omega
      | succ k =>
          simp only [stmtTokens, List.cons_append, parseStmt]
          rw [ih k suffix (by simp only [stmtSize] at h; omega)]
          simp

theorem parseStmt_complete (s : Stmt) :
    parseStmt (stmtSize s + 1) (stmtTokens s) = some (s, []) :=
  by simpa [List.append_nil] using parseStmt_complete_aux s (stmtSize s) [] (Nat.le_refl _)

theorem exprSize_le_tokenLength (e : Expr) : exprSize e ≤ (exprTokens e).length := by
  induction e <;> simp [exprSize, exprTokens, *] <;> omega

theorem stmtSize_le_tokenLength (s : Stmt) : stmtSize s ≤ (stmtTokens s).length := by
  induction s with
  | skip => simp [stmtSize, stmtTokens]
  | assign x e =>
      have he := exprSize_le_tokenLength e
      simp [stmtSize, stmtTokens]
      omega
  | branch c yes no ihyes ihno =>
      have hc := exprSize_le_tokenLength c
      simp [stmtSize, stmtTokens]
      omega
  | boundedLoop n body ih => simp [stmtSize, stmtTokens, ih]; omega

theorem parseProgram_complete (s : Stmt) : parseProgram (stmtTokens s) = some s := by
  have hp := parseStmt_complete_aux s (stmtTokens s).length [] (stmtSize_le_tokenLength s)
  have hp' : parseStmt ((stmtTokens s).length + 1) (stmtTokens s) = some (s, []) := by
    simpa using hp
  unfold parseProgram
  rw [hp']
  rfl

abbrev Env := String → Nat

def evalExpr (env : Env) : Expr → Nat
  | .nat n => n
  | .add a b => evalExpr env a + evalExpr env b
  | .less a b => if evalExpr env a < evalExpr env b then 1 else 0

def update (env : Env) (x : String) (value : Nat) : Env := fun y => if y = x then value else env y

def iterate {α : Type} (f : α → α) : Nat → α → α
  | 0, value => value
  | n + 1, value => iterate f n (f value)

def evalStmt : Env → Stmt → Env
  | env, .skip => env
  | env, .assign x e => update env x (evalExpr env e)
  | env, .branch c yes no =>
      match evalExpr env c with
      | 0 => evalStmt env no
      | _ + 1 => evalStmt env yes
  | env, .boundedLoop n body => iterate (fun state => evalStmt state body) n env
termination_by env s => stmtSize s
decreasing_by
  all_goals simp_wf
  all_goals simp [stmtSize] at *
  all_goals omega

inductive Graph where
  | halt
  | write : String → Expr → Graph
  | choose : Expr → Graph → Graph → Graph
  | repeatFuel : Nat → Graph → Graph
  deriving DecidableEq, Repr

def graphSize : Graph → Nat
  | .halt => 0
  | .write _ _ => 1
  | .choose _ yes no => graphSize yes + graphSize no + 1
  | .repeatFuel _ body => graphSize body + 1

def compile : Stmt → Graph
  | .skip => .halt
  | .assign x e => .write x e
  | .branch c yes no => .choose c (compile yes) (compile no)
  | .boundedLoop n body => .repeatFuel n (compile body)

def runGraph : Env → Graph → Env
  | env, .halt => env
  | env, .write x e => update env x (evalExpr env e)
  | env, .choose c yes no =>
      match evalExpr env c with
      | 0 => runGraph env no
      | _ + 1 => runGraph env yes
  | env, .repeatFuel n body => iterate (fun state => runGraph state body) n env
termination_by env graph => graphSize graph
decreasing_by
  all_goals simp_wf
  all_goals simp [graphSize] at *
  all_goals omega

theorem compile_preserves_execution (env : Env) (s : Stmt) :
    runGraph env (compile s) = evalStmt env s := by
  induction s generalizing env with
  | skip => simp [compile, runGraph, evalStmt]
  | assign x e => simp [compile, runGraph, evalStmt]
  | branch c yes no ihyes ihno =>
      cases h : evalExpr env c <;> simp [compile, runGraph, evalStmt, h, ihyes, ihno]
  | boundedLoop n body ih =>
      induction n generalizing env with
      | zero => simp [compile, runGraph, evalStmt, iterate]
      | succ n ihN => simp [compile, runGraph, evalStmt, iterate, ih, ihN]

theorem accepted_source_compiles_correctly (tokens : List Tok) (s : Stmt)
    (h : parseProgram tokens = some s) (env : Env) :
    runGraph env (compile s) = evalStmt env s := compile_preserves_execution env s

theorem source_roundtrip_compiles_correctly (s : Stmt) (env : Env) :
    parseProgram (stmtTokens s) = some s ∧
      runGraph env (compile s) = evalStmt env s :=
  ⟨parseProgram_complete s, compile_preserves_execution env s⟩

end Nabt.SLGECore
