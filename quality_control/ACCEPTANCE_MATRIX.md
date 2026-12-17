# Independent verifier acceptance matrix

This verifier was written from the entire public application README, engineering contract, and Phase 3 brief. The writer did not read reference implementation source or derive expected reports by running an application. Fixtures declare exclusion labels and eligible baseline/candidate scores before constructing delivery records. Expected reports aggregate those known truths. Full schema, every value and recursively sorted keys are asserted for every valid case. Counts require exact integers, not booleans; metrics require finite JSON numbers or the specified null. Numeric comparison tolerance is 1e-8; the supplied threshold must be preserved exactly as a parsed number.

Initial suite inventory: **467 independently reported subcases: 54 valid and 413 invalid**. Invalid inventory contains 205 logical invalid mutations, each with absent and sentinel output, plus three aliases. No case is skipped after another case fails. Infrastructure errors fail closed and are separately named. Filtering reports only selected subcases; a filtered run is not a full-suite claim. Four independent candidate containers may execute concurrently; receipt ordering and byte-equivalence checks remain deterministic.

V01-public and V02-public use trusted copies of the actual public files with private literal main/clean expected JSON. Both omit optional threshold flags to verify CLI defaults. The additional manual V01/V02 fixtures use distinct selected IDs. Seeds use novel per-seed run identifiers as well as novel family/sample IDs. Strict-loader subcases insert duplicate keys, NaN, Infinity and overflowing exponents into otherwise fully valid shapes for every file kind; schema-invalid malformed examples are additional coverage.

| Requirement | Cases and assertions |
|---|---|
| R01 strict input validation | All `I-*`: malformed JSON in four file kinds, duplicate keys and nested duplicate, nonfinite/overflow, required fields/files, wrong types, IDs, duplicates, references including unselected data, attempts/scores/status, flags, selection/family. Nonzero plus nonempty stderr. |
| R02 run isolation | V10-unselected equals V10-direction in bytes despite same-model unrelated duplicate/conflicting records; explicit swapped run IDs; G cases novel IDs. |
| R03 earliest valid completion | V01, V03, V05 and G later-completion transformation: failure at smaller numeric attempt beats later pass; gaps and shuffled delivery. |
| R04 duplicate reconciliation | V01, V04, V05; G delivery transformation changes duplicate count only; duplicate within conflicting identity counted. |
| R05 contradictory attempts | V04 includes repeated 0/1 outcomes and pending in one identity, fallback completion; V01 has no fallback; V03/G have fallback/later conflicts. |
| R06 exact content compatibility | V07 changes whitespace, answer, nested context, array order, 1 versus 1.0, true versus 1; G answer transformation recomputes complete report. |
| R07 descriptive metadata ignored | V07 Unicode/key reorder/extra field; G metadata transformation identical bytes. |
| R08 policy compatibility | V06 policy-version and policy-ID cases; G071 mismatching-policy scenario, exclusion precedence. |
| R09 standalone denominators | V01/V03 missing eligible completions but existing scores; V08 zero/empty; all valid full-report comparisons. |
| R10 paired metrics/delta | V06 matching policy asymmetric population; V10 direction nonzero delta; G019/G203; full-report fractions. |
| R11 transition identities | V02 all four transitions, V10 swap, all full-report cases plus independent transition-count identity. |
| R12 union/exclusion precedence | V06 simultaneous content/policy/missing, absence each side; all cases assert union identity. |
| R13 exact thresholds | V09 nine pair/coverage edge combinations, unequal denominator, two unrounded 1/3 precision cases; G threshold transformation. |
| R14 empty/no-overlap/nulls | V08 both empty, each single empty, missing completions, disjoint, real completed-zero; V06 no policy overlap. |
| R15 deterministic bytes | V04 permutation, G019/G071/G203 permutations and repeats; object/file/sample/registry/row order, renamed manifests; metadata/later transformations. |
| R16 CLI and exact report | Every case subprocess interface; V02 nested parent creation, overwrite sentinel; complete shape/types/keys/sorted IDs; flags and invalid CLI cases. |
| R17 filesystem preservation | Every input hash before/after; all 410 nonalias invalid subcases cover absent/preserved sentinel output; direct/symlink/hardlink output aliases preserve input. |
| R18 independently unseen data | Seeds 19,71,203, 12–30 novel samples, labels predetermined, full report, errors/pending/gaps/conflicts/duplicates, permutations, repeated cases and metamorphisms. |

Mutation targets: B01 V03/V05; B02 V04/V05; B03 V07; B04 V06-policy-version; B05 V03; B06 V06-matching-policy; B07 V06; B08 G019 (base plus permutation); B09 V08; B10 I-attempt-bool/I-score-bool/I-duplicate. Mutation execution outcomes must be recorded by the integration owner; these mappings are coverage intentions, not claimed kills.

Review limitations: no application/reference execution was performed by the verifier writer. Exact run outcomes, throughput, security/isolation, baseline/reference repeated rewards and mutation results belong to actual integration receipts. The suite does not grade exotic Unicode/filesystem behavior excluded by the brief. Valid metamorphisms compare full expected reports, and byte equivalence is additionally checked when the base case is present in the selected run. A filtered permutation without its base still has full semantic assertions but cannot assert cross-case byte equivalence. Test execution is delegated through the trusted executor and no candidate code is imported into the trusted process.

## Phase 3+ extension (supersedes initial inventory count)

The original467 cases remain unchanged; exactly V11-jsonl-unicode and V11-jsonl-escaped were added. Current required suite: **469subcases=56valid+413invalid**. The original Phase3 matrix is preserved under phase3_remediation/ACCEPTANCE_MATRIX.phase3-original.md.

| Requirement | Additional case/assertion |
|---|---|
| R01 | Both V11 fixtures are legal UTF8 JSONL and must be accepted, not rejected due to Unicode line separators. Existing invalid cases unchanged. |
| R06 | Literal Unicode content remains exact canonical evaluation content; escaped representation decodes equivalently. |
| R10 | Independently declared paired truth:3pairs, each2/3accuracy,delta0; complete report asserted. |
| R15 | V11-jsonl-escaped requires V11-jsonl-unicode and identical report bytes within implementation. Dependency survives staged batches and diagnostic selection. |
| R16 | Successful CLI/full report and explicit case IDs; exact469case inventory enforced for authoritative success. |
| R17 | Full original input-byte hashes preserved for both Unicode representations. |
| R18 | New private Unicode fixtures use independently declared outcomes, not reference-generated goldens. |

Staged benchmark failure can stop after a genuine executed failed batch; unexecuted cases are listed, not passed or failed. Authoritative success still requires all469 unique required cases and matching execution receipts. Filtered diagnostics remain non-authoritative even when selected cases pass. No old467/467receipt proves this patched revision. Actual runtime evidence lives only in phase3_remediation and is distinguished from local/mock tests.
