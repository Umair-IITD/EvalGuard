# Architecture

```mermaid
flowchart LR
  subgraph Author["Trusted authoring host"]
    P["Frozen public export"] --> C["Trusted coordinator"]
    C --> G["Docker grader and private verifier"]
    G --> M["Verdict, manifest and aggregation"]
  end
  subgraph VM["Separate solver guest"]
    S["Root-owned protected supervisor"] --> W["Nonroot isolated workspace and agent"]
    W --> S
  end
  C -->|"18 public files over verified SSH"| S
  S -->|"bounded package after termination"| C
  subgraph Review["Independent private reviewer"]
    X["Verified ZIP or Git archive extraction"] --> D["Fresh original image and actual solve.sh"]
    D --> R["Trusted Docker grading and separate receipts"]
  end
```

The task defines observable CLI behavior, the starter and public data. The coordinator owns run identity, budgets, public hashes and evidence. The protected supervisor owns process containment, cleanup and artifact access. The nonroot agent starts in a fresh public workspace. The grader evaluates the collected package against private fixtures in disposable offline containers. The trusted host owns expected results, verdicts and rewards. Aggregation uses valid attempts from the same experiment.

A reviewer can validate the archived freeze offline, then build and grade the original task independently. Fresh deterministic reproduction has its own receipts and image identity. [Security model](SECURITY_MODEL.md) · [Protocol](EVALUATION_PROTOCOL.md) · [Reproduction](../REPRODUCTION.md)
