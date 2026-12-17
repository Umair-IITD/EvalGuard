# Repair the EvalGuard evaluation comparison engine

EvalGuard is an offline command-line application used by an AI research organization to compare model evaluation runs across evolving benchmark datasets. Its current reports can be misleading when result deliveries repeat, attempts disagree, executions are incomplete, dataset samples change, or scoring policies differ.

Repair the existing application in `/workspace` so it produces accurate, reproducible comparisons for the supplied data and previously unseen valid inputs. Preserve the documented command-line interface:

`python -m evalguard compare --baseline RUN_ID --candidate RUN_ID --data-dir PATH --output PATH`

Support the documented optional minimum-pair and minimum-coverage flags. The application README defines the complete input schemas, reconciliation policies, compatibility rules, metric definitions, output schema, exclusion precedence, validation and error behavior. These are requirements: correctly validate inputs and references, reconcile repeated and conflicting attempts, select eligible completions, establish sample and scoring compatibility, calculate standalone and paired metrics, report coverage and transitions, account for exclusions, handle empty cases, and produce deterministic JSON reports. Preserve all input files and existing output on invalid input. Deliver the repaired runnable application under `/workspace`; the command must write the report at the requested path. Work offline and do not generate new evaluation scores or hardcode fixture-specific outputs. Any internal implementation satisfying the documented behavior is acceptable.
