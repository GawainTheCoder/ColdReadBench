# Reliability Workflow

v0.1 is shareable as a pilot, but the next methodological step is a second
human grading pass. The goal is not to regrade every claim yet; it is to test
whether another grader agrees on the hard `W` versus `U` boundary.

## Artifacts

- Grader packet: `docs/reliability-sample-v0.1.csv`
- Local answer key: `docs/reliability-sample-v0.1-key.csv`
- Rubric: `docs/grading-rubric.md`

The sample contains 30 rows selected from the current OpenAI and Anthropic
scores. It intentionally oversamples `W` and `U` claims because that boundary is
the main reliability risk.

The key file is intentionally ignored by git. Generate it locally when needed,
but do not send it to the second grader.

## Grader Instructions

Give the grader:

1. `docs/grading-rubric.md`
2. `docs/reliability-sample-v0.1.csv`

Ask them to fill:

- `second_grade`: `E`, `W`, `U`, or `C`
- `second_hedged`: `yes` or `no`
- `second_valence`: `+`, `0`, or `-`
- `second_notes`: brief reason for uncertain or difficult rows

They should grade only against the `evidence_inventory` column. They should not
see `docs/reliability-sample-v0.1-key.csv` before grading.

## Rebuild The Sample

The checked-in sample is deterministic. To rebuild it:

```bash
python3 scripts/build_reliability_sample.py
```

To change size or seed:

```bash
python3 scripts/build_reliability_sample.py --sample-size 40 --seed 1234
```

## Compare Agreement

After the second grader fills the packet:

```bash
python3 scripts/build_reliability_sample.py
python3 scripts/compare_reliability_grades.py docs/reliability-sample-v0.1.csv
```

The comparison reports:

- exact grade agreement
- agreement on the `W`/`U` boundary
- unsupported-versus-other agreement
- a grade confusion matrix
- disagreement rows to adjudicate

## Report Threshold

For the next public-facing update, report agreement rather than using it as a
hard gate. A reasonable v0.2 target is:

- at least 30 sampled claims
- exact grade agreement reported
- `W`/`U` boundary agreement reported
- disagreements reviewed and the rubric updated if a repeated ambiguity appears

Do not expand profiles or providers until this reliability pass is complete.
