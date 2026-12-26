# Coupon Targeting with Causal ML (Uplift Modeling) — Project Brief

> This file gives Claude Code the full context of the project. Read it fully before doing
> any work, and keep the **Status** section at the bottom up to date.

---

## 1. Who I am and why this project exists

- **Me:** Adhya Jain, B.Tech CSE (AI & ML), Manipal University Jaipur, graduating 2028.
  Know Python, PyTorch, C++, JavaScript/React, Node.js, PostgreSQL, Docker, Kafka; published
  CV research (hybrid CNN–Transformer); studied Machine Learning and Recommender Systems.
- **Target roles:** this is my **primary project for ML / AI / Data Science internship
  roles**, and my **second project for SDE roles** (the production side matters for those).
- **Why this project:** causal ML is used heavily in industry (marketing spend, discounts,
  notifications, retention offers) but almost no students know it. Its results can be
  **evaluated honestly**, because the main dataset comes from a real randomized experiment.
- **Related projects (separate repos):** a delivery route optimizer (primary SDE project)
  and a distributed job scheduler (Python + Postgres). Both are kept fully separate from
  this project.

### Rules for working with me (important)
1. **I must be able to explain every line in an interview.** For anything non-trivial,
   explain the idea, the maths in plain words, and the trade-off. Prefer clear code.
2. **I implement the core uplift models myself** (S-, T-, X-learner, class transformation).
   Libraries (scikit-uplift, CausalML) are used **only to cross-check** my implementations
   and for data loaders / synthetic data generators.
3. **Measure everything, honestly.** All numbers come from held-out data and are generated
   by scripts, never typed by hand. Report confidence intervals.
4. **Never claim real business impact.** Results are "offline evaluation on a randomized-trial
   dataset". Money figures are **simulated** under stated assumptions and labelled as such.
5. Small, focused commits. Update the Status section as we go.

---

## 2. The problem

A company has a coupon budget. The usual approach trains a model to predict **who is likely
to buy** and sends coupons to the top of that list. But many of those people would have bought
**anyway**, so their coupons are wasted, and some people buy **less** when contacted.

**Uplift modeling** predicts something different: **how much a coupon changes each person's
chance of buying.** Target the people it actually persuades.

### The four customer groups (core idea; explain this everywhere)
| Group | Without coupon | With coupon | Should we target? |
|---|---|---|---|
| **Persuadables** | don't buy | buy | **Yes**, the only group a coupon helps |
| **Sure things** | buy | buy | No, wasted coupon |
| **Lost causes** | don't buy | don't buy | No, wasted coupon |
| **Sleeping dogs** | buy | don't buy | **Never**, contact hurts |

### Formal definition
For user `i` with features `x`, treatment `T ∈ {0, 1}` (coupon or not) and outcome `Y`
(e.g. conversion):

    uplift(x) = P(Y = 1 | T = 1, X = x) − P(Y = 1 | T = 0, X = x)

This is the **Conditional Average Treatment Effect (CATE)**. We never observe both outcomes
for the same person (the "fundamental problem of causal inference"), which is why
**randomized data** is needed to estimate and evaluate it.

---

## 3. Data

| Dataset | What it is | Use |
|---|---|---|
| **Criteo Uplift Prediction Dataset** | ~14M users from a real randomized ad experiment; 12 anonymized features (f0–f11), `treatment`, `exposure`, `visit`, `conversion`. Treated:control is imbalanced (~85:15). Conversion is very rare. | **Main benchmark** |
| **Hillstrom (MineThatData) email dataset** | 64,000 customers randomly split into Men's email / Women's email / no email; outcomes visit, conversion, spend; **readable features** (recency, history, channel, zip code, newbie…) | Second dataset; the interactive "Beat the model" demo |
| **Synthetic data** (CausalML generators, or my own) | Data where the **true** uplift of every user is known | Testing estimator correctness; "Campaign replay" demo |

Notes:
- Check each dataset's documentation and licence for exact columns and versions.
  scikit-uplift has fetchers (`fetch_criteo`, `fetch_hillstrom`).
- Criteo: use **`treatment` (assignment)** as T, not `exposure`. This is the intent-to-treat
  effect, which is what was randomized. Know this distinction for interviews.
- Develop on a **subsample** (e.g. 1–2M rows) on my laptop; run final results on the full
  data (laptop with care, or Colab).

---

## 4. Models

### 4.1 Baselines (to beat)
| Model | Idea |
|---|---|
| **Random targeting** | Lower bound |
| **Response / "buy-likelihood" model** | What most companies do: predict P(buy), target the top. Usually trained on all data or the treated group. This is the main baseline. |

### 4.2 Uplift models (core: implement myself)
| Model | Idea | Notes |
|---|---|---|
| **S-learner** | One model with T as a feature; uplift = f(x, 1) − f(x, 0) | Simple; can underestimate effects (T may be ignored by trees) |
| **T-learner** | Separate models for treated and control; uplift = f₁(x) − f₀(x) | Simple; noisy when one group is small (Criteo control is only ~15%) |
| **X-learner** | Impute individual effects with the other group's model, fit models to them, combine with propensity weights | Designed for imbalanced groups, so it fits Criteo well. In an RCT the propensity is **known** (treatment ratio); use it. |
| **Class transformation** | Transform the label so one classifier estimates uplift directly (adjusted for unequal treatment ratios) | Elegant; know the derivation |

Base learner: **LightGBM** (fast on CPU, handles large data). Logistic regression as a sanity check.

### 4.3 Optional / stretch
- **DR-learner** (doubly robust) and/or **R-learner**
- **Uplift trees** (split criterion based on difference in treatment effect)
- Multi-treatment uplift on Hillstrom (Men's vs Women's email vs none)

---

## 5. Evaluation (the numbers for my resume)

Because treatment was randomized, the **actual** uplift of any group of users can be measured
on held-out data as (conversion rate of treated) − (conversion rate of control) within that
group. This is what makes the evaluation honest.

| # | Evaluation | Metric |
|---|---|---|
| 1 | **Qini and uplift curves** on held-out Criteo data | Qini coefficient / AUUC for every model and baseline |
| 2 | **Uplift at k** | Actual uplift among the top 10% / 20% / 30% targeted |
| 3 | **Decile check** | Sort users into 10 groups by predicted uplift; compare predicted vs **actual** uplift per group (should line up and decrease) |
| 4 | **Synthetic ground truth** | Error between estimated and true individual effects (PEHE); catches bugs real data can't |
| 5 | **Second dataset** | Same metrics on Hillstrom: does the ranking of models hold? |
| 6 | **Uncertainty** | Bootstrap confidence intervals on all headline metrics; results across several seeds |
| 7 | **Cross-check** | My S/T/X-learners vs scikit-uplift / CausalML versions give similar results |

### Business layer (simulated, clearly labelled)
- **Budget optimiser:** given a budget, coupon cost and margin per order, choose who to target
  and report extra orders and profit.
- **Profit curves:** profit vs share of users targeted, for each strategy.
- **Wasted coupons:** share of the buy-likelihood model's coupons that went to users who would
  have bought anyway (estimated per segment, since individuals can't be observed both ways).

**Target resume bullet (fill in real numbers only):**
> **Coupon targeting with causal ML.** Built uplift models (S/T/X-learners implemented from
> scratch) that predict who buys *because* of a discount. On Criteo's ~14M-user randomized-trial
> dataset (offline evaluation), uplift targeting captured X% more additional conversions than
> buy-likelihood targeting at the same budget (Qini +Y), and cut wasted coupons by Z%. Served
> via a FastAPI scoring service (p99 N ms), with parallel, resumable batch scoring of all ~14M users.

---

## 6. Production side (what makes it count for SDE roles too)
- **Reproducible training pipeline:** config file → data split → train → evaluate → saved
  model + metrics JSON (seeded).
- **Simple model registry:** versioned model files + metrics + config in Postgres (or a
  folder with a manifest to start).
- **Scoring API (FastAPI):** score one user or a batch; measure p50/p99 latency.
- **Batch scoring (inside this project, not the job scheduler):** split millions of users into
  chunks, score them with parallel worker processes, resumable; report total time and throughput.
- **Always keep a random holdout group** (never targeted) in the simulated policy, which is how
  companies keep measuring real impact after launch. Explain why.

---

## 7. Website (React)

The site must make visitors **feel** the problem in 15 seconds, not read a chart about it.

1. **Campaign replay (landing page):** split screen with the same customers shown as dots.
   Left: buy-likelihood targeting. Right: uplift targeting. Press "Run campaign": dots light up
   (green = bought because of coupon, grey = would have bought anyway / wasted, red = bought
   less because contacted), with live counters for money spent, extra orders and profit.
   **Runs on synthetic data where true effects are known; say so on the page.** Show the real
   Criteo results as group-level numbers next to it.
2. **"Beat the model" (interactive):** the visitor plays marketing manager with Hillstrom's
   readable features, picks who gets the budget, then sees how their choice compares with the
   model's.
3. **Proof:** Qini curves, results table with confidence intervals, decile chart, model
   comparison, cross-check with libraries.
4. **Score a customer:** pick a held-out user, see predicted uplift, segment and decision
   (calls the live API).
5. **How it's built:** architecture, API latency, batch-scoring run (time, throughput).
6. **Technical report:** method, results, limitations, next steps.

Precompute curves and metrics as JSON after training so most pages run in the browser with no
server; only "Score a customer" calls the API.

A **60–90 second screen recording** of the campaign replay goes at the top of the README.

---

## 8. Tech stack

| Layer | Choice |
|---|---|
| Data and modeling | **Python 3.11+**, pandas / Polars, NumPy, scikit-learn, **LightGBM** |
| Cross-check and data | scikit-uplift, CausalML (verification and generators only) |
| Experiments | Config files (YAML), seeded runs, results as JSON/CSV; optionally MLflow |
| Charts | matplotlib (report), Recharts or Plotly (site) |
| Tests | pytest (+ Hypothesis for metric properties) |
| API | **FastAPI**; model loaded at startup |
| Storage | **PostgreSQL** (registry, run metadata); files for models |
| Batch scoring | Python multiprocessing, chunked Parquet output (`batch/score_all.py`) |
| Frontend | **React** + Tailwind; animated canvas/SVG for the campaign replay |
| CI | GitHub Actions: tests + a small end-to-end train/eval on a tiny sample |
| Deployment | Free hosting: Vercel (site), Render free plan (API, Docker), Supabase Storage (private data). AWS was dropped by the owner. |

**My setup:** Windows laptop (12th-gen Intel i7, no GPU), no Docker locally. LightGBM runs
fine on CPU; use subsamples for development and Colab if full runs are too slow.

---

## 9. Repository layout (target)

```
uplift-coupons/
├── CLAUDE.md                this file
├── README.md                problem in plain words, demo GIF, headline results, how to run
├── docs/
│   ├── METHODS.md           each model: idea, maths in plain words, pros/cons
│   ├── RESULTS.md           generated tables and charts
│   └── REPORT.md            short technical report
├── configs/                 experiment configs (YAML)
├── uplift/
│   ├── data/                loaders (criteo, hillstrom, synthetic), splits
│   ├── models/              baselines.py, s_learner.py, t_learner.py, x_learner.py,
│   │                        class_transformation.py
│   ├── metrics/             qini.py, uplift_at_k.py, deciles.py, bootstrap.py, pehe.py
│   ├── business/            budget_optimizer.py, profit_curves.py
│   └── pipeline/            train.py, evaluate.py, registry.py
├── api/                     FastAPI scoring service
├── batch/                   chunked, parallel, resumable batch scoring
├── web/                     React site
├── notebooks/               exploration only (nothing important lives only here)
├── tests/
├── data/                    (git-ignored) downloaded datasets
└── .github/workflows/ci.yml
```

---

## 10. Milestones (about 7–8 weeks; each ends with tests passing and results regenerated)

1. **Data and baselines.** Loaders for Criteo, Hillstrom and synthetic data; stratified
   train/test split (by treatment and outcome); random and buy-likelihood baselines;
   **Qini/AUUC and uplift@k implemented myself** and checked against scikit-uplift on the
   same predictions. *Done when:* metrics match the library, baselines have a results table.
2. **Meta-learners.** S- and T-learner; then X-learner (with known RCT propensity) and class
   transformation. Cross-check against CausalML / scikit-uplift.
3. **Rigour.** Synthetic-data PEHE tests, decile checks, bootstrap confidence intervals,
   multiple seeds, Hillstrom results. Write docs/METHODS.md.
4. **Business layer.** Budget optimiser, profit curves, wasted-coupon analysis (simulated,
   labelled).
5. **Production.** Training pipeline from config, model registry, FastAPI scoring service
   with latency measurement, chunked parallel batch scoring.
6. **Website.** Campaign replay, Beat the model, Proof, Score a customer, How it's built.
7. **Ship.** Free deploy (Vercel + Render + Supabase), CI, README with demo video, docs/REPORT.md.

**Stretch goals:** DR-/R-learner, uplift trees, multi-treatment uplift on Hillstrom,
Kafka-based real-time scoring of events.

---

## 11. Interview preparation (keep notes in docs/METHODS.md as we build)
Be ready to explain simply:
- Why predicting "who will buy" is the wrong target for coupons.
- The four customer groups, and why sleeping dogs matter.
- Why we can't observe individual uplift, and why randomized data solves evaluation.
- How a Qini curve is computed and read.
- S- vs T- vs X-learner: when each works, and why X-learner suits imbalanced groups.
- Why `treatment` and not `exposure` on Criteo (intent-to-treat).
- Why keep a holdout group after launch.
- What could go wrong in production (drift, changing coupon values, novelty effects).

---

## 12. Status
- [x] M1 Data, baselines, metrics (metrics match scikit-uplift exactly; tests pass)
- [x] M2 Meta-learners (S/T/X/CT implemented; S/T cross-checked; tuned; full Criteo x 5 seeds done)
- [x] M3 Rigour (synthetic, deciles, CIs, Hillstrom, 5 seeds; docs/METHODS.md; X-learner matches CausalML exactly)
- [x] M4 Business layer (profit curves, budget optimiser, wasted coupons, holdout: docs/BUSINESS.md, summarised in docs/REPORT.md)
- [x] M5 Production (pipeline, registry, API, batch scoring): docs/PRODUCTION.md
- [x] M6 Website (dark, for a shop deciding who gets a discount: Dashboard per shop, Plan a campaign (customer list -> who to send to, cost, profit, CSV), Check one customer, Shops, How it works)
- [x] Real-shop features: owner accounts (server-enforced, each owner sees only their shops), measured results from a random held-back group (bootstrap CIs), edit settings without retraining, delete a shop, column matching, messy-file checks, CSV/Excel import, currency per shop
- [x] Evidence lives only in docs/evidence.html (uplift/pipeline/export_evidence.py), not on the site
- [x] Shops (uplift/shops/): any shop's past campaign -> data checks (block if no control group, too little data, non-random coupons; suggests a random test) -> own X-learner + bootstrap CIs -> profit-based decisions with reasons. Built-in: Demo store (SIMULATED, 17 signals) and Hillstrom email test (real, weak evidence)
- [~] M7 Ship (CI, Docker, demo video, docs/REPORT.md done; free deploy prepared: render.yaml, web/vercel.json, Supabase mirror in uplift/shops/cloud.py, steps in docs/DEPLOY.md; not yet run)

### Results so far
Final multi-seed numbers: docs/RESULTS_FULL.md (generated by `python -m uplift.pipeline.report_staged`).
Dev-sample numbers: docs/RESULTS.md.
