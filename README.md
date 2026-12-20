# TopoGen code release (staging)

This directory stages the code package associated with the AAAI 2027 submission for review before publication.

## Components

- `traffic/`: traffic generation demo, Traffic-TopoBench files, batch experiment runners, and traffic evaluation code.
- `spice/`: SPICE evaluation and baseline code from the companion TopoGen v2 package.

The two subdirectories came from separate source trees inside the supplied release archive. Their relationship, supported commands, dependencies, and exact correspondence to the paper should be checked before publishing this repository.

## Publication checks still needed

- Reconcile dataset counts and missing modality files with the paper.
- Clarify how failed and missing predictions enter reported metrics.
- Confirm whether the released traffic evaluator matches the evaluator version used to produce the paper's scores; the staged script currently aligns nodes by array index, while the rebuttal describes minimum-cost one-to-one coordinate matching.
- Check that all experiment scripts and input data needed to reproduce the paper are present.
- Review licenses and third-party assets across both components.
- Document environment setup and run commands for each component.

This is a staging package, not yet a validated reproduction release.
