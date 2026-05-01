# Quality Gate Checklist

Use this checklist for deterministic quality gate review and final human merge review.
Optional manual AI review may use the same checklist, but it is not an automated gate.

## Task Fit

- [ ] The work maps to one Linear issue or local issue draft.
- [ ] Acceptance criteria are explicit and testable.
- [ ] The implementation does not include unrequested scope.
- [ ] Removed systems remain removed: Antigravity/Gemini and GLM are not routed.
- [ ] Symphony is documented only and not implemented.

## Code And Artifact Quality

- [ ] Scripts use Python standard library only.
- [ ] Scripts do not call external APIs.
- [ ] Scripts do not automate subscription-only tools through browser/RPA.
- [ ] Scripts fail clearly with non-zero exit codes on validation failure.
- [ ] Generated files are local Markdown artifacts.
- [ ] Placeholders are honestly labeled.
- [ ] Completed handoff contains no unresolved placeholders or pending quality status.
- [ ] Artifact bundle references the same issue, PR draft, quality gate, handoff, and review pack.

## Evidence

- [ ] Verification commands are listed.
- [ ] Outputs are summarized accurately.
- [ ] CI result is recorded.
- [ ] Candidate quality gate result is recorded for real work items.
- [ ] Candidate quality gate includes artifact bundle validation.
- [ ] Candidate quality gate includes manifest freshness preflight.
- [ ] Artifact manifest is generated after final artifact refresh.
- [ ] Artifact manifest contains all required roles and current git context.
- [ ] Review pack commit matches the manifest `git_head` or explicit expected commit.
- [ ] Freshness check passes after manifest generation.
- [ ] Risks and known gaps are recorded.
- [ ] Manual steps are separated from automated steps.

## Merge Gate

- [ ] CI passes.
- [ ] Automated quality gate passes.
- [ ] Developer-to-Evaluator handoff validates.
- [ ] Evaluator verdict is recorded before human merge.
- [ ] Human has reviewed residual risk.
- [ ] Human performs merge manually.
- [ ] No workflow or script performs automatic merge.
