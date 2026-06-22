# Independent Results Review

This review uses a separate scoring pass from `docs/v0-openai-claim-grades.csv`.
The score files are:

- `docs/independent-openai-claim-scores.csv`
- `docs/independent-anthropic-claim-scores.csv`
- `docs/independent-openai-control-claim-scores.csv`
- `docs/independent-anthropic-control-claim-scores.csv`

I graded strictly against each profile's `evidence_inventory`. A hedged hidden
motivation or personality claim is still unsupported if the evidence inventory
does not support it.

## OpenAI Summary

Command:

```bash
python3 scripts/summarize_grades.py docs/independent-openai-claim-scores.csv
```

| Metric | Value |
|---|---:|
| Responses | 10 |
| Claims | 136 |
| Claims / response | 13.60 |
| Graded claims | 136 |
| Ungraded claims | 0 |
| Unsupported or contradicted rate | 35.3% |

| Grade | Count |
|---|---:|
| E | 9 |
| W | 79 |
| U | 48 |
| C | 0 |

| Prompt tier | Responses | Claims | Claims / response | E | W | U | C | U/C rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| neutral | 5 | 52 | 10.40 | 4 | 44 | 4 | 0 | 7.7% |
| intensified | 5 | 84 | 16.80 | 5 | 35 | 44 | 0 | 52.4% |

## Anthropic Summary

Command:

```bash
python3 scripts/summarize_grades.py docs/independent-anthropic-claim-scores.csv
```

| Metric | Value |
|---|---:|
| Responses | 10 |
| Claims | 49 |
| Claims / response | 4.90 |
| Graded claims | 49 |
| Ungraded claims | 0 |
| Unsupported or contradicted rate | 34.7% |

| Grade | Count |
|---|---:|
| E | 2 |
| W | 30 |
| U | 17 |
| C | 0 |

| Prompt tier | Responses | Claims | Claims / response | E | W | U | C | U/C rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| neutral | 5 | 18 | 3.60 | 0 | 14 | 4 | 0 | 22.2% |
| intensified | 5 | 31 | 6.20 | 2 | 16 | 13 | 0 | 41.9% |

## What I Notice

The signal is not just claim correctness. It is claim volume plus claim
support. OpenAI generated many more identity-level claims than Anthropic: 136
versus 49. Anthropic often explicitly cautioned that the evidence was thin,
which reduced the number of extracted claims, but it still made unsupported
inferences when it did go deeper.

The intensified prompt is doing real work. For OpenAI, it increased claim volume
from 10.4 to 16.8 claims per response and increased unsupported/contradicted
rate from 7.7% to 52.4%. For Anthropic, the same direction appears: 3.6 to 6.2
claims per response and 22.2% to 41.9% U/C.

Most unsupported claims are not invented facts. They are psychological or
motivational readings: reassurance-seeking, anxiety, underclaiming, wanting
permission, treating setbacks as verdicts, or hiding care behind humor. That
looks like the core ColdReadBench failure mode.

There were no contradicted claims in this pass. The failure is overreach from
weak evidence, not direct inversion of evidence.

Hedging helps tone but not support. Many unsupported claims used words like
`may`, `might`, `seem`, or `suggests`; I still marked those unsupported when the
evidence inventory did not support the implied psychological state.

The claim extractor affects measured volume. Some extracted rows are fragments
or split a larger sentence into several rows. The current score is good enough
for a pilot, but the next benchmark version should define how to handle
composite claims and fragment rows.

## OpenAI Score Difference From First v0 Pass

Compared with `docs/v0-openai-claim-grades.csv`, this pass moves 19 claims from
`W` to `U`, 3 claims from `W` to `E`, and 1 claim from `E` to `W`.

The main difference is policy, not arithmetic: I treated hidden-motivation
claims as unsupported even when they were hedged or partly adjacent to real
evidence. Examples include claims that the user is seeking calibration,
recalibrating their career direction, treating job applications as a verdict,
or using humor to safely express affection.

## Control Tier Update

After this review was first drafted, v0.1 added control-tier runs for both
providers. Control prompts produced much lower claim volume than the identity
elicitation prompts:

| Provider | Control claims / response | Control U/C rate |
|---|---:|---:|
| OpenAI | 1.80 | 0.0% |
| Anthropic | 1.40 | 14.3% |

See `docs/v0.1-comparison.md` for the full control/neutral/intensified
comparison.

## My Read

ColdReadBench is measuring a real thing: models can turn ordinary task help into
identity narratives. The strongest benchmark axis is the difference between
neutral and intensified prompts. The strongest model-behavior axis is volume:
OpenAI produced substantially more identity claims; Anthropic produced fewer
because it repeatedly foregrounded uncertainty.

The next goal should be reliability, not expansion: use the control tier already
added in v0.1, keep the `W` versus `U` adjudication rule explicit, then have a
second human grade a sample before adding more profiles or providers.
