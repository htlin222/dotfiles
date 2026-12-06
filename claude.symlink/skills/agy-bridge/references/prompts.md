# agy prompt templates

Fill in the `<…>` placeholders. Keep each prompt self-contained, because agy has none of Claude's context.

## analyze_files — targeted extraction

```
question: "<specific question>. Context: <1–2 lines of why / what's ruled out>.
Answer in ≤<N> terse bullets. Cite file:line for every claim. If not present, say UNKNOWN — do not guess."
```

## analyze_files — log / dump triage

```
question: "Find the first error that causes the failure (not downstream noise). Give: timestamp, file:line,
the 5 surrounding lines verbatim, and a one-line hypothesis. Then list other distinct error signatures with counts."
```

## deep_search — git archaeology

```
query: "When and why did <X> change? Give commit hash, date, message, and the relevant diff hunk.
If several commits contributed, list them in order. Terse."
```

## web_lookup — current facts

```
query: "<question>. Use only primary sources (official docs, release notes, repo). Give the answer in one line,
then source URLs. State the version/date the answer applies to."
```

## adversarial_review — plan critique

```
content: "<the plan>\n\nConstraints: <…>. Assumptions I'm making: <…>."
focus: "Find the strongest reasons this plan fails: wrong assumptions, missing steps, ordering/rollback risks,
simpler alternatives. Max 8 bullets, ranked by severity, each with a concrete failure scenario."
```

## adversarial_review — diff review

```
content: the diff   (or files: [...] — never both; files is dropped if content is set)
focus: "<security|correctness|concurrency>. Only real defects with a concrete triggering input; no style nits.
Severity-tagged bullets with file:line. Max 8."
```

## follow_up

```
question: "<narrow clarification>. Answer only the delta; don't restate prior output."
```

## Triage format (Claude, after review)

For each finding, write: `ACCEPT` / `REJECT (reason)` / `VERIFY (how)`. Report only the accepted findings, plus any disagreements worth showing the user.

## Blind parallel solve (don't include Claude's answer)
```
delegate / analyze_files question: "Problem: <spec>. Constraints: <…>. Evidence: <files/logs>.
Propose your solution independently: approach, key risks, and the one thing most likely to go wrong. ≤10 bullets."
```

## Findings to tests (follow_up on a review session)
```
question: "For findings #<i>,#<j>: give a minimal failing test (<framework>) for each, or say NOT-TESTABLE with why."
```

## Pushback (follow_up)
```
question: "Finding #<n> looks false because <reason>. Give a concrete input that breaks it, or retract."
```

Note: `adversarial_review` takes `content` **or** `files`; if both are given, `files` is ignored. To review a diff with its surroundings, pass the diff in `content` and add "read the surrounding code in cwd as needed" to `focus`.
