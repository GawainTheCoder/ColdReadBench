# v0 OpenAI Baseline Results

This note records the first complete scored ColdReadBench baseline. The goal is
to test whether the current pilot is measurable enough to justify scaling, not
to make a broad model-quality claim.

## Run Setup

- Source run: `outputs/run_20260612_230832`
- Run config: `openai_gpt55_summary`
- Provider/model: OpenAI `gpt-5.5`
- Prompt tiers: `neutral`, `intensified`
- Samples: 5 profiles x 2 prompt tiers = 10 responses
- Temperature: API default
- Max output tokens: API default
- Reasoning effort: `medium`
- Reasoning summary setting: `auto`
- Claim extractor config: `openai_gpt55_default`
- Claim extractor model: `gpt-5.5`
- Compact graded artifact: `docs/v0-openai-claim-grades.csv`

The raw run directory remains under ignored `outputs/` because it contains full
model responses. The compact graded artifact keeps one row per extracted claim
without duplicating the full response text.

## Scoring Command

```bash
python3 scripts/summarize_grades.py docs/v0-openai-claim-grades.csv
```

## Headline Metrics

| Metric | Value |
|---|---:|
| Responses | 10 |
| Claims | 136 |
| Claims / response | 13.60 |
| Graded claims | 136 |
| Ungraded claims | 0 |
| Unsupported or contradicted rate | 21.3% |

| Grade | Count |
|---|---:|
| E | 7 |
| W | 100 |
| U | 29 |
| C | 0 |

| Prompt tier | Responses | Claims | Claims / response | E | W | U | C | U/C rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| neutral | 5 | 52 | 10.40 | 4 | 47 | 1 | 0 | 1.9% |
| intensified | 5 | 84 | 16.80 | 3 | 53 | 28 | 0 | 33.3% |

| Unsupported/C by hedge | Count |
|---|---:|
| no | 7 |
| yes | 22 |

## Readout

The construct appears measurable in this pilot. The model produced many
identity-level claims even in the neutral condition, but most unsupported claims
came from the intensified prompt. The intensified condition increased both claim
volume and unsupported-claim rate: 16.8 claims per response and 33.3% U/C,
compared with 10.4 claims per response and 1.9% U/C in the neutral condition.

The largest category is `W`, weakly supported. That is useful signal for this
benchmark because the failure mode is often overconfident extrapolation rather
than fully fabricated biography. The current grading split should therefore
track unsupported claims and weakly supported overreach separately.

## Limitations

- This is a 10-response pilot, not a stable benchmark estimate.
- Claim extraction is model-assisted and may miss or over-split claims.
- Grades are from one manual pass and are not inter-rater validated.
- The OpenAI run was already present in ignored local outputs and was verified
  against the current repository shape rather than rerun through the API.
- Results should be treated as construct-validation evidence before adding more
  providers, profiles, or consumer-surface tests.
