# Phase 5B container cleanup evidence

Phase 5B ran the trusted Docker checks with a unique container ownership label for each operation. Phase 5B+ read the archived command records and matched successful create stdout IDs to removal arguments.

| Operation | Create records | Removal records | Missing matching IDs |
| --- | ---: | ---: | --- |
| Baseline | 8 | 8 | None |
| Apply | 1 | 1 | None |
| Oracle | 469 | 468 | `c4e3cf6f03c01c9d43ce225c33052edb815506c3a660dc08bd8f56d59928a319` |
| Shortcut | 10 | 9 | `9cc7f5d8a73eb325f27d3a8888b3bd66e319d506919f521687d3bca5b5eaca2a` |

No archived removal command referenced an ID absent from its create log. The two gaps have no established cause.

Every final label-filtered absence check recorded exit zero with an empty result. The final unfiltered container ID/state inventory matched the initial inventory, which contained one unrelated stopped container. These are observations at the final checks. Per-container removal command history is incomplete for the oracle and shortcut.

[Raw command and process receipts](../quality_control/phase5b_reproduction/) · [Final inventory](../quality_control/phase5b_reproduction/CONTAINER_INVENTORY_AFTER.json)
