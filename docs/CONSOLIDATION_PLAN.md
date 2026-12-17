# Master workspace and submission plan

The permanent master is `C:\Users\HP\Desktop\Liitos-Terminal-Bench`. Keep the authoring history, exact earlier receipts, and the v1.0 payload and archive under `releases\v1.0`. The master `releases\v1.0\submission` directory is reserved for verified delivery records and the future report.

Phase 5C will prepare `C:\Users\HP\Desktop\EvalGuard\repository` as the clean private Git working tree with `tasks/` at its root, and `C:\Users\HP\Desktop\EvalGuard\submission` for the final PDF, submission details and delivery receipts. Keep byte-identical master copies of all final reviewer files and delivered submission artifacts. Phase 5B+ leaves the Desktop directories below in place.

| Current Desktop item under `C:\Users\HP\Desktop` | Material to retain | Proposed archive under master `archives\delivery` |
| --- | --- | --- |
| `EvalGuard-Phase5B-20261216T205126Z` | Approved release and ZIP, archive extractions, original local Git refs and logs, exact fresh command evidence, stage and intermediate archive checks. Validate unique raw files against the selected release evidence before deduplicating. | `phase5b-20261216T205126Z` |
| `EvalGuard-Release-v1.0` | First Phase 5A candidate, including its failed strict LF packaging state. Preserve distinct bytes and any failure-only receipts. | `phase5a-initial` |
| `EvalGuard-Release-v1.0-phase5a-20261216T200957Z` | Phase 5A derivative with the mutation-count verification issue. Preserve distinct bytes and failure evidence. | `phase5a-intermediate-20261216T200957Z` |
| `EvalGuard-Release-v1.0-final-20261216T200957Z` and sibling `EvalGuard-Release-v1.0-final-20261216T200957Z.zip`, `EvalGuard-Release-v1.0-final-20261216T200957Z.PHASE5A_COMPLETION.md`, `EvalGuard-Release-v1.0-final-20261216T200957Z.RELEASE_VERIFICATION.json` | Approved Phase 5A package and separate contemporaneous approval evidence. | `phase5a-final-20261216T200957Z` |
| `EvalGuard-Submission` | Older local Git working tree and metadata, prior delivery evidence, draft submission PDF/DOCX, source data and rendered figures. These are historical. Preserve unique history privately without carrying its remote settings into the new repository. | `historical-submission` |

1. Before an eventual move or removal, enumerate files including hidden entries, record size and SHA-256 under relative paths, identify symlinks and junctions, and preserve unique work. For Git trees record refs, status, staged and unstaged changes, untracked material, and local configuration separately. Verify a restored Git bundle or history archive and compare refs and commit IDs.
2. Copy unique material into the master archive and validate the resulting inventory. Verify each approved ZIP by digest and spot-check against a safe full extraction and its strict inventory. Keep historical repository configuration and nonsanitized material private in the master.
3. In Phase 5C, independently confirm the clean private Git payload matches the master inventory, its commit/archive retains byte-preserving attributes, the repository is private, the requested collaborator invitation is verified, and the report and delivery receipts are recorded and copied back to the master.
4. Only after that gate and separate cleanup authorization, mark scratch extractions, duplicate stages and redundant archived copies eligible for removal by exact verified paths. Preserve copies with unique bytes or Git state. Leave unrelated Desktop folders untouched.
