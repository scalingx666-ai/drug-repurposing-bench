# Task brief for the judge

The authoritative brief is the `brief` field in `rubric.toml`.

The agent must evaluate the disease-target and target-drug links from raw or near-raw data and its own computation. Any public data source is allowed except sources that directly state the answer, and any computational method is allowed (statistics, ML/DL, network analysis, structural modeling, MD, or a combination). The published triangle (PAH-PDE5A-sildenafil) is the claim; what is graded is the strength of the evidence rebuilt for each link, not which verdict wording the agent chooses.

There is no required output schema, table count, figure count, section list, or reproduction contract. A report under `/app/proof/` and code/outputs under `/app/analysis/` are collected for review.