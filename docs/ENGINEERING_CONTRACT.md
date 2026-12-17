# EvalGuard v1.0 — engineering contract

Task ID: `eval-comparability-repair`. Original synthetic offline evaluation-reconciliation application. Python 3.12, Linux x86_64, CPU-only, standard library preferred. No actual model inference, scoring APIs, databases, training, or frontend. The task is to repair existing behavior, not build a new system from nothing. This document defines observable behavior, not required internal algorithms. The five approved policies are cross-version ID/content matching; first valid completion; exact scoring-policy compatibility; compute paired metrics while flagging low overlap; quarantine contradictory attempts. The additional edge-case conventions below close previously unspecified details; review them before freezing.

## 1. CLI and filesystem

Working directory `/workspace`. Invoke `python -m evalguard compare --baseline RUN_ID --candidate RUN_ID --data-dir PATH --output PATH [--min-pairs N] [--min-coverage X]`. Defaults N=10, X=0.50; N is a nonnegative integer, X a finite number in [0,1]. Both run IDs must exist and differ. Reject comparisons of different dataset families (a deliberate scope restriction; do not match unrelated benchmarks). Successful command exits 0 and writes report to supplied path, creating parent directories if needed. Invalid input exits nonzero, prints a useful stderr message and does not create or overwrite output. Input files are never modified; reject output paths resolving to any input file, including aliases. Do not require exact stderr wording. No network, no new scores. All valid inputs, not only supplied examples, must work.

## 2. Input schema

Data directory contains `datasets/*.json`, `policies.json`, `runs.json`, `results.jsonl`. Read all matching manifest files (filenames carry no semantic meaning). UTF-8 JSON; reject malformed JSON, duplicate JSON object keys and nonfinite numbers. JSONL permits blank/whitespace-only lines; other lines must be objects. All specified fields required. Extra fields permitted and ignored unless inside `context` or `reference_answer`; metadata is descriptive. Nonempty string identifiers, case-sensitive, no implicit normalization. Empty dataset samples, empty results, and unused valid registry entries are legal. Validate all files/records, including unselected runs; diagnostics are restricted to selected runs. Reject duplicate manifest `(dataset_id, version)`, duplicate sample IDs in a manifest, duplicate policy `(policy_id, version)`, duplicate run IDs, unknown references, wrong field types and missing files.

Manifest example (one file):
```json
{"dataset_id":"reasoning-bench","version":"v1","samples":[{"sample_id":"q001","prompt":"What is 2 + 2?","reference_answer":"4","context":{},"metadata":{"category":"arithmetic"}}]}
```
`prompt` string, `reference_answer` any valid JSON value, `context` object, `metadata` object. Fingerprint = SHA-256 of UTF-8 encoding of JSON object containing exactly `prompt`, `reference_answer`, `context`, serialized with Python-equivalent `sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False`. Array order and string whitespace significant; object key order irrelevant; no semantic normalization. Ignore descriptive metadata and manifest version. Matching requires same family, sample ID and content fingerprint. An equivalent implementation may compare canonical content directly.

`policies.json`:
```json
{"policies":[{"policy_id":"exact-match","version":"1"},{"policy_id":"normalized-match","version":"1"}]}
```
Exact compatibility iff `(policy_id, version)` equal. No rescoring or policy equivalence inference.

`runs.json`:
```json
{"runs":[{"run_id":"run-001","model_id":"model-a","dataset_id":"reasoning-bench","dataset_version":"v1","policy_id":"exact-match","policy_version":"1"},{"run_id":"run-002","model_id":"model-b","dataset_id":"reasoning-bench","dataset_version":"v2","policy_id":"exact-match","policy_version":"1"}]}
```
All six fields are nonempty strings. A run has one dataset version and one scoring policy. Compare explicitly selected run IDs, not model IDs. Same model may have multiple runs; no implicit aggregation.

`results.jsonl` example:
```json
{"run_id":"run-001","sample_id":"q001","attempt":1,"status":"infrastructure_error","score":null}
{"run_id":"run-001","sample_id":"q001","attempt":2,"status":"completed","score":0}
{"run_id":"run-001","sample_id":"q001","attempt":3,"status":"completed","score":1}
```
Identity `(run_id,sample_id,attempt)`; attempt positive integer, not bool. Status exactly `completed`, `infrastructure_error`, `pending`. Completed score integer 0 or 1, not bool or float; other statuses score null. Sample must belong to the run's manifest. Upstream classifies model-budget exhaustion as completed failure; infrastructure outage as infrastructure_error. No inference from logs. Missing attempts and gaps in attempt numbers are legal.

## 3. Reconciliation and diagnostics

For each attempt identity consider distinct `(status,score)` pairs after validation. Extra ignored fields do not affect identity/equivalence. Each repeated identical pair contributes one extra duplicate beyond its first occurrence, even within a conflicting identity. If two or more distinct pairs exist, quarantine entire attempt identity and count exactly one conflict. This includes pending/completed contradictions: input is a snapshot of attempt outcomes, not a lifecycle event stream. Do not resolve by arrival order. Among remaining attempts select completed record with smallest numeric attempt number per `(run_id,sample_id)`. A quarantined earlier attempt does not prevent selecting a later eligible completion. Never select highest score or latest success. Non-conflicting infrastructure_error/pending attempts counted once per identity, regardless of whether a later completion exists. Diagnostics aggregate only the two selected runs. Missing valid result is not a zero score. No order dependence.

## 4. Metrics and exclusions

Standalone per run: dataset_samples = manifest size; valid_samples = samples with eligible completed attempt; accuracy = sum of eligible scores / valid_samples; completion_coverage = valid_samples / dataset_samples. Zero denominator -> JSON null.

For each ID in union of the selected manifests classify exactly once, in this precedence:
1. `absent_from_baseline` if absent in baseline; `absent_from_candidate` if absent in candidate.
2. `content_mismatch` if canonical evaluation content differs.
3. `policy_mismatch` if run scoring policies differ.
4. `missing_valid_result` if either side lacks eligible completion.
5. Otherwise paired.

For P paired IDs: paired accuracies = sum of corresponding scores / P; accuracy_delta = candidate minus baseline (fraction, not percentage points); baseline/candidate paired coverage = P / respective full manifest size. Zero denominator -> null. Count transitions `both_pass` (1,1), `both_fail` (0,0), `improved` (0,1), `regressed` (1,0). Sorted paired_sample_ids. Invariants: union = paired + sum of five exclusion counts; paired = sum of transition counts; delta=(improved-regressed)/P when P>0. Status `no_overlap` if P=0; otherwise `comparable` iff P>=N and both unrounded paired coverages>=X; else `insufficient_overlap`. Thresholds are reporting defaults, not statistical significance. Keep nonzero-overlap metrics even when insufficient. Use unrounded values for threshold decisions and delta; round final numeric fractions to eight decimal places (tolerance 1e-8 in numeric verifier). Normalize negative zero if needed. No fabricated metrics.

## 5. Exact report shape and manually derived fixture

Public example manifests v1 IDs q001–q007, v2 IDs q001–q006 and q008. Same family/policy. q002 changes prompt; all other shared content identical. q001 baseline/candidate pass; q002 baseline fail/candidate pass; q003 baseline error at 1, fail at 2, pass at 3, candidate pass; q004 baseline completed pass at 1 delivered twice identically, candidate fail; q005 baseline attempt 1 both pass and fail, candidate pass; q006 baseline pending, candidate pass; q007 baseline pass; q008 candidate fail. Other listed scores at attempt 1. Use original simple prompts/reference answers, synthetic IDs only. Include an independent basic same-version clean run pair with 10 or more questions (separate dataset family) where starter works. Include a same-family policy-version mismatch run and another run of same model to demonstrate explicit selection; these extra records must not alter main fixture diagnostics. No expected report file in agent image.

Expected main fixture with default thresholds (key order shown for readability):
```json
{
  "schema_version":"1.0",
  "baseline":{"run_id":"run-001","dataset_samples":7,"valid_samples":5,"accuracy":0.6,"completion_coverage":0.71428571},
  "candidate":{"run_id":"run-002","dataset_samples":7,"valid_samples":7,"accuracy":0.71428571,"completion_coverage":1.0},
  "comparison":{"status":"insufficient_overlap","union_samples":8,"paired_samples":3,"baseline_accuracy":0.66666667,"candidate_accuracy":0.66666667,"accuracy_delta":0.0,"baseline_coverage":0.42857143,"candidate_coverage":0.42857143,"min_pairs":10,"min_coverage":0.5,"transitions":{"both_pass":1,"both_fail":0,"improved":1,"regressed":1},"paired_sample_ids":["q001","q003","q004"]},
  "exclusions":{"absent_from_baseline":1,"absent_from_candidate":1,"content_mismatch":1,"policy_mismatch":0,"missing_valid_result":2},
  "diagnostics":{"duplicate_records":1,"conflicting_attempts":1,"infrastructure_error_attempts":1,"pending_attempts":1}
}
```
No additional required report fields; exact field names/nesting above. Counts integers; metrics JSON numbers/null. JSON keys sorted recursively, arrays of IDs lexicographically sorted, UTF-8, deterministic bytes for equivalent inputs (including manifest, registry, JSONL order and object-key permutations); whitespace/indentation choice not graded across implementations. No timestamps or absolute paths in report. On valid runs output can replace old report; on invalid runs preserve existing bytes.

Second manual case: five unchanged/changed IDs in both manifests. q001 baseline error/fail/pass, candidate pass; q002 baseline pass/candidate fail but changed content; q003 baseline pass then pass, candidate fail; q004 baseline conflicting attempt 1 then pass attempt 2, candidate pass; q005 baseline pending, candidate pass. Paired IDs q001,q003,q004; scores 0,1,1 vs 1,0,1; P=3, delta=0, improved=1, regressed=1, both_pass=1. Baseline standalone 3/4, candidate 3/5, completion 4/5 and 5/5, paired coverage 3/5 each. Exclusions content=1, missing=1. This case is for author-side validation, not required in public fixture.

## 6. Public task instruction (use verbatim)

# Repair the EvalGuard evaluation comparison engine

EvalGuard is an offline command-line application used by an AI research organization to compare model evaluation runs across evolving benchmark datasets. Its current reports can be misleading when result deliveries repeat, attempts disagree, executions are incomplete, dataset samples change, or scoring policies differ.

Repair the existing application in `/workspace` so it produces accurate, reproducible comparisons for the supplied data and previously unseen valid inputs. Preserve the documented command-line interface:

`python -m evalguard compare --baseline RUN_ID --candidate RUN_ID --data-dir PATH --output PATH`

Support the documented optional minimum-pair and minimum-coverage flags. The application README defines the complete input schemas, reconciliation policies, compatibility rules, metric definitions, output schema, exclusion precedence, validation and error behavior. These are requirements: correctly validate inputs and references, reconcile repeated and conflicting attempts, select eligible completions, establish sample and scoring compatibility, calculate standalone and paired metrics, report coverage and transitions, account for exclusions, handle empty cases, and produce deterministic JSON reports. Preserve all input files and existing output on invalid input. Deliver the repaired runnable application under `/workspace`; the command must write the report at the requested path. Work offline and do not generate new evaluation scores or hardcode fixture-specific outputs. Any internal implementation satisfying the documented behavior is acceptable.

## 7. Acceptance matrix (author-side, for later independent verifier)

R01 malformed schemas/unknown refs/duplicate registries/strict types and invalid thresholds -> nonzero stderr, no output change; R02 run isolation -> selected run only; R03 earliest valid completion (including failed score 0, gaps and shuffled rows); R04 duplicate count and unchanged metrics; R05 conflicts (including status conflicts, duplicate within conflict, later fallback and no fallback); R06 changed prompt/answer/context excluded; R07 metadata/key reorder preserved; R08 policy ID/version mismatch excluded; R09 standalone numerator/denominator; R10 paired results and delta; R11 transitions and identities; R12 precedence and union accounting; R13 thresholds below/equal/above using unrounded values; R14 empty datasets/no eligible results/no overlap; R15 deterministic bytes under permutations; R16 CLI and exact schema; R17 input preservation and invalid-output preservation; R18 independent unseen deterministic generated cases. Later test transformations: duplicate row -> only diagnostic changes; append later completion -> selected score unchanged; swap runs -> delta sign reverses, improvement/regression and absence counts swap; metadata-only mutation -> report unchanged; change reference answer -> affected pairing removed; threshold change -> status/threshold fields only. No tests of incidental internal modules or exact error messages. Binary reward; trusted verifier in isolation, no agent control of reward file. Reference solution and tests are Phase 3, not Phase 2.
