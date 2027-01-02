# Reviewer keyed exhaustive batches — 2027-01-02

## Live evidence
- [Production 53244616829](https://github.com/RelictSNG/Humshri-Build/actions/runs/53244616829) passed exact-source and Project gates, Planner, new numbered-v2 Developer, packaging, dependency preparation and real offline Android unit tests. Reviewer inference progressed past the old input-plan bound; its result failed `reviewer_contract_coverage_count`. The full canonical criterion array was not returned. This was a malformed/incomplete review, not a validated substantive rejection; Attestor/Publisher never ran.
- [Finalizer 53245069498](https://github.com/RelictSNG/Humshri-Build/actions/runs/53245069498) success, one finalized, zero blocked. The acquired lease did not remain stuck.

## Architecture
- Replace the production single long coverage-list protocol with keyed-batches-v2, at most three canonical criteria per independent tool call (up to three batches). Each call sees exact candidate diff, full relevant task/scope/security and verified test evidence. Each batch requires exact named keys (`c0` etc.), explicit dispositions and allowed evidence IDs. Host validates each independent decision and canonical evidence and aggregates all groups in exact original criterion order. A missing key fails closed; no inferred positive dispositions, no bypass of scope/security, no merging of contradictory verdicts into approval. All groups must approve. One structural repair per entire review; valid negative decisions are never retried until approval. Group rationale and aggregate findings stay bounded.
- Existing exact Reviewer output/attestation schema remains unchanged; production entrypoint explicitly selects new protocol. Legacy list parser remains for compatibility. No browser source or UI files changed, no paid service or fallback.

## Verification
- 156 focused local tests passed. [Full exact validation 53245236402](https://github.com/RelictSNG/Humshri-Build/actions/runs/53245236402) artifact `Humshri-Control-Plane-Validation-579`: 1010 tests, no failures, network disabled, no secrets mounted. Private source `6868cae517f01f5dc4cfc0f046d352dd27553f5b`, application baseline `bf03a321b0466143ddb28ce7c881a35a45e1372c`, public validation workflow `ecf1d7516a77a0edc18d053a127e65dc26ff2b5d`. Live workflow blob unchanged `78d0872721dc1d304be4307b95c56bc96702fbe9`.
- Next: confirm live exhaustive review, exact Attestor and private draft publication. Do not merge app code or implement redesign while verifying pipeline.
