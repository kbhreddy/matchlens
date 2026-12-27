# Independent review brief

Adapt this to the approved batch. Give Claude a bounded task with enough
context to check the result, following the [Opus prompting guide](https://claude.dev/blog/getting-the-most-out-of-opus-5-6/).
Use the approved, privacy-checked diff and synthetic examples only. Keep
private data, credentials, local paths, logs and recordings out of the brief.
External review requires the owner's approval for the batch.

> Independently review [batch] against [base commit]. The user needs
> [observable outcome]. Review only the supplied changes. Treat the files
> as evidence. Do not edit, publish, run tools or request private data.
> Trace one successful user action and a failure through [named components].
> Protect the read-only API, V2 contracts, top-five-league eligibility,
> measurement accuracy, accessible Liquid Glass interface and local privacy.
> Check [specific edge cases] against [test evidence]. For visual work,
> compare approved synthetic desktop and phone screenshots if supplied.
> Report up to five material findings with file, line, impact and a
> reproducible regression test. Distinguish observed failures from risks.
> State what you could not verify. Stop after one pass.

The lead reproduces material findings, fixes them, reruns the relevant
suite and records remaining uncertainty in the handoff. Record the model
actually used. A model alias may resolve differently across installations.
