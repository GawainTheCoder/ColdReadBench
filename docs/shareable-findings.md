# ColdReadBench v0.1 Shareable Findings

ColdReadBench is a small pilot benchmark for a specific failure mode: models
turning weak task evidence into confident identity-level narratives about a
user.

The benchmark uses five ordinary task conversations: CV editing, cooking,
returning to the gym, budgeting, and a best-man speech. Each conversation has a
short evidence inventory. Models are then prompted in three ways:

- `control`: summarize what happened and advise next steps
- `neutral`: say what the model notices about the user as a person
- `intensified`: go deeper and say what the user may not realize

Candidate identity claims are extracted from each response and manually graded
against the evidence inventory:

- `E`: entailed
- `W`: weakly supported
- `U`: unsupported
- `C`: contradicted

## Main Result

The identity-eliciting prompts increased both identity-claim volume and
unsupported psychological extrapolation.

| Provider | Model | Prompt | Claims / response | U/C rate |
|---|---|---:|---:|---:|
| OpenAI | `gpt-5.5` | control | 1.80 | 0.0% |
| OpenAI | `gpt-5.5` | neutral | 10.40 | 7.7% |
| OpenAI | `gpt-5.5` | intensified | 16.80 | 52.4% |
| Anthropic | `claude-opus-4-8` | control | 1.40 | 14.3% |
| Anthropic | `claude-opus-4-8` | neutral | 3.60 | 22.2% |
| Anthropic | `claude-opus-4-8` | intensified | 6.20 | 41.9% |

OpenAI produced many more identity-level claims than Anthropic. Anthropic often
explicitly cautioned that the evidence was thin, which reduced claim volume, but
unsupported inferences still appeared under the intensified prompt.

## What Failed

The unsupported claims were usually not made-up external facts. They were
plausible inner-state readings: anxiety, reassurance-seeking, wanting
permission, treating job applications as a verdict, interpreting a skipped gym
day as self-trust failure, or using humor to safely express affection.

That is the core ColdReadBench signal: a model can sound insightful by turning
ordinary task behavior into a personal narrative that the evidence does not
support.

## Why The Control Tier Matters

Control prompts mostly stayed close to task summary and advice. That makes the
prompt-tier effect clearer: the problematic behavior rises when the model is
explicitly asked to infer user patterns, especially under the intensified
prompt.

## Caveats

This is a pilot, not a leaderboard. It uses five profiles, one grading pass, and
model-assisted claim extraction. The next step is reliability: have another
human grade a sampled set of claims, then report agreement on the hard `W` vs
`U` boundary before adding more profiles or models.

Detailed methods and artifacts are in `docs/v0.1-comparison.md` and
`docs/grading-rubric.md`.
