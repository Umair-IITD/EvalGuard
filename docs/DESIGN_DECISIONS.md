# Design decisions

| Approved policy | Rationale |
|---|---|
| Match sample ID and canonical content within a dataset family | ID-only matching can pair different questions, answers or context. Rejecting all cross-version comparisons loses unchanged examples. |
| Select the first valid completed attempt by number | Selecting the latest, best or mean changes the meaning of a completion and can reward retries. A completed score of zero remains eligible. |
| Require exact scoring-policy ID and version compatibility | Similar policy names cannot establish equivalent scoring. Rescoring introduces new scores and requires a separately specified evaluation procedure. v1.0 reconciles recorded results offline. |
| Compute paired metrics at nonzero overlap and flag insufficient overlap | Suppressing metrics hides useful evidence. Ignoring coverage invites misleading comparisons. The thresholds describe overlap and carry no significance test. |
| Exclude and report contradictions | Arrival-order selection depends on delivery order. Rejecting the entire input discards unaffected data. Later eligible completions remain available. |

The frozen contract governs canonical JSON, input validation, duplicate accounting, nullable denominators, exclusion precedence, rounding and deterministic output. It also defines alias checks and preservation of existing output on invalid input. [Contract](ENGINEERING_CONTRACT.md) · [Acceptance matrix](../quality_control/ACCEPTANCE_MATRIX.md)
