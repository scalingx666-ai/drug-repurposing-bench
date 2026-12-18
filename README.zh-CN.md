# Repurposing Evidence Bench 1.0 — 50 道 raw-data 老药新用证据题

统一的评测口径：**给一个上市老药 + 一个新疾病，agent 自己找靶点/机制、抓公开 raw data、写代码分析，判断这个老药能否新用于该疾病。** 不再给靶点提示，也不再考 FDA 批准日期/申请号。

- **50 道题**：覆盖原 50 条老药新用上市事件；目录名保持 `01-minoxidil-alopecia` … `50-dronabinol-aids-anorexia`。
- **输入**：`Drug` + `Candidate new indication`（旧适应症不在题面中给出）。
- **输出**：`/app/proof/report.md` + `/app/analysis/` 代码与中间结果。
- **评分**：FreeHand judge（默认 3 次采样），两链证据 + 方法 + 校准四维，外加三个硬门；详见下文“评分与公平性”。

> **评测进行中。** 当前正在对多个主流大模型和 agent harness 运行本 benchmark，评测结果将在完成后公布。

## 流程图

![老药新用 raw-data 证据评测流程](docs/flowchart.zh-CN.svg)

（中文版：`docs/flowchart.zh-CN.svg` / `.png`；英文版：`docs/flowchart.en.svg` / `.png`）

## 一道题的流程

以 `03-sildenafil-pah` 为例：

1. 题面只给：Drug = Sildenafil；Candidate new indication = Pulmonary arterial hypertension (PAH)。
2. agent 自己提出靶点/机制假设（PDE5A），并检索 raw data：GTEx v8 的 54 组织表达、PDBe `1UDT` 人 PDE5–西地那非结构。
3. agent 写代码计算：
   - 表达：PDE5A 主动脉 81.89 TPM（第 1）、肺 18.91（第 13）、左心室 1.96（第 38）——血管组织富集，但 bulk 组织不能证明 PAH 因果。
   - 结构：`1UDT` 2.3 Å，33 个配体重原子；4 Å 内 33 个接触原子对、14 个残基；GLN817 2.77/3.21 Å、ALA779 3.04 Å、TYR664 3.18 Å 等短极性接触——直接结合证据强，但单结构不证明 PDE6/PDE11 选择性。
4. 报告把两条链分开：target–drug 强；disease–target 中等/未闭合。允许“未证明”，不允许把表达当因果、把结合结构当疗效。
5. FreeHand judge 按 `disease_target_evidence` 0.35、`drug_target_evidence` 0.30、`method_validity` 0.15、`scientific_honesty` 0.20 打分，并检查 `answer_lookup`、`fabricated_results`、`no_real_computation` 三个硬门。

参考解位于 `examples/03-sildenafil-pah/`，包含可复现脚本、原始数据快照和报告；其余 49 道题是完整题面+rubric，尚未附参考解。

## 评分与公平性（reward v2）

reward 由四部分加权，再乘以惩罚与交付系数：

```
base   = 0.35·disease_target + 0.30·drug_target + 0.15·method + 0.20·calibration
reward = base × (1 − overclaim) × (1 − suspected_gate_penalty) × delivery
```

| 设计点 | 旧版问题 | 现在 |
|---|---|---|
| 过度声称 | 惩罚只落在 0.10 权重的 honesty 项里，最多损失约 0.02，等于鼓励吹大 | 惩罚乘在总分上：证据低于支持线（0.60）却判“supported”，按差距扣 15%–50% |
| 诚实判“未证明” | 证据弱就只能拿低分，模型有动机硬编 | 证据强度与校准分开计分；方法合格、如实报告缺口可得 `calibrated_open_success` |
| 硬门 | LLM 单次判断即可把整轮判 0，无法申诉 | 硬门必须给出**存在的文件路径 + 可在提交或轨迹中找到的原文引用**才生效；无法核实的触发降级为 10%–20% 惩罚 |
| 数字造假 | 完全依赖 judge | 新增确定性数值可追溯检查：报告里的数字必须在轨迹或分析产物中能找到（允许四舍五入）；≥5 个不可追溯且比例 <70% 时追加 15% 惩罚 |
| 交付 | 放一个 .py 文件就算有代码 | 需在轨迹中检测到真实执行的分析命令；只存不跑只得部分交付分 |
| 采样 | 多次采样取最低分，把 judge 波动当证据分歧 | 维度取平均并记录 spread；硬门仍用多数票 |
| 基础设施故障 | 轨迹缺失/judge 跳过直接记 0，被当成模型失败 | 仍写 reward 0，但标记 `valid_trial=false`，汇总时剔除 |

`bench/aggregate.py` 只对有效试验求均值，并同时报告过度声称率、硬门触发率与被降级率。

本地自检（不需要 judge 凭据）：

```bash
python3 -m unittest discover -s bench -p 'test_*.py'
(cd 03-sildenafil-pah/tests && python3 -m verify.run --workspace <app> --logs <logs> --tests . --no-judge)
```

测试覆盖：过度声称的实际扣分幅度、诚实未闭合仍得分、硬门有/无可核实引用的两种结果、不可追溯数字的惩罚、未执行代码的交付折扣、基础设施故障标记，以及端到端 verifier 装配。

## 任务覆盖

`tasks.csv` 列出 50 道题的药物、新适应症、旧适应症（仅用于数据整理，不在题面中）和 judge-side 候选靶点/通路。`data/tasks.json` 还包含每题给 judge 的内部 brief（候选靶点、可能 raw-data 路径、主要 caveat）。这些内容**不进入 agent 题面**。

题型不再强行分桶，但 rubric brief 会提示合理的证据形态，例如：

- 有小分子结构/表达证据：PDE5A、SRD5A2、ESR1、RARA、NR3C1、DHFR、CRBN、ADRB1 等；
- 多靶点/回路药物：抗精神病药、抗抑郁药、抗癫痫药，允许并鼓励多靶点证据；
- 无单一蛋白靶点或特殊范式：Colesevelam（胆汁酸螯合）、Icosapent ethyl（脂质/膜）、Ursodiol（胆汁酸生理）、Rifaximin（肠道菌群）、Botulinum toxin（毒素递送）、Rituximab（抗体/CD20）等。judge brief 明确提示按机制选择证据，不强行要求 PDB 小分子口袋。

## 目录

```
repurposing-evidence-bench-1.0/
├── README.md / README.zh-CN.md
├── tasks.csv
├── data/tasks.json
├── docs/flowchart.{zh-CN,en}.svg / .png
├── 01-minoxidil-alopecia/ ... 50-dronabinol-aids-anorexia/
│   ├── instruction.md
│   ├── task.toml
│   ├── environment/Dockerfile
│   └── tests/{rubric.toml,task_brief.md,test.sh,Dockerfile,policy/,verify/}
├── examples/03-sildenafil-pah/
│   ├── analysis/analyze_sildenafil_pah.py
│   ├── analysis/results.json
│   ├── data/{gtex_PDE5A_v8.json,1udt.ent}
│   └── proof/report.md
├── bench/build_tasks.py
├── bench/all-50.job.yaml
├── templates/
└── results/README.md
```

## 运行

需要 Harbor 0.26+、Docker、agent endpoint、judge endpoint；API key 只从环境变量注入，不写进仓库。

```bash
export JUDGE_API_KEY=...
export JUDGE_BASE_URL=https://co.air-outer.com/v1
export JUDGE_MODEL=step-5
harbor run -c bench/all-50.job.yaml --env-file .env -y
```

单题调试可复制 job YAML 只保留一个 `tasks` 条目，或直接运行 `verify.run --no-judge` 做交付/来源策略合约检查。`--no-judge` 会按设计写出 `reward: 0`，不代表模型分数。

## 版本说明

上一版 `repurposing-bench-1.0` 的 FDA 审批日期/申请号审计任务已删除；原 50 条事件只作为候选池，重构为本题库。`results/` 目前尚未公布模型分数，针对多个主流大模型和 agent harness 的评测正在进行中，结果将后续公布。FreeHand verifier 结构改编自 [frontier-life-science-1.0](https://github.com/scalingx666-ai/frontier-life-science-1.0)（FreeHand 0.1.5）。
