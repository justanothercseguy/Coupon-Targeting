# Coupon targeting with causal ML

Decide **who should get a discount** by predicting how much the discount *changes* each customer's
chance of buying, not just how likely they are to buy.

**Live demo:** [coupon-targeting.vercel.app](https://coupon-targeting.vercel.app). It runs on free
hosting, so the first request can take about a minute while the server wakes up. Create an account,
pick a built-in example shop, and plan a campaign.

![Dashboard for a shop: latest plan, profit as more discounts are sent, customer types](docs/media/dashboard.png)

[Tour of the site (MP4, under 2 minutes)](docs/media/demo.mp4) ·
[Technical report](docs/REPORT.md) · [Methods explained](docs/METHODS.md) ·
[Evidence (HTML)](docs/evidence.html) · [Deploying for free](docs/DEPLOY.md)

## The problem

Most coupon campaigns send discounts to the customers most likely to buy. Many of them would have
bought anyway, so the discount is margin given away, and a few buy *less* when contacted. What
matters is the **uplift**: P(buy | coupon) − P(buy | no coupon).

| Customer type | Without coupon | With coupon | Send a coupon? |
|---|---|---|---|
| Persuadable | doesn't buy | buys | **Yes** |
| Sure thing | buys | buys | No, wasted discount |
| Lost cause | doesn't buy | doesn't buy | No, wasted discount |
| Sleeping dog | buys | doesn't buy | **Never** |

Uplift can't be observed for a single person (nobody is seen both with and without a coupon), so it
is estimated from randomized experiments and checked on held-out customers.

## What I built

**1. Uplift models and metrics, written from scratch** (`uplift/models`, `uplift/metrics`)
- S-, T- and X-learners and the class-transformation method, on LightGBM base learners.
- Baselines: random targeting and a standard "likely buyer" response model.
- Qini and uplift curves, Qini coefficient, AUUC, uplift in the top k%, decile tables and
  bootstrap confidence intervals.
- Tests check that the curves and scores (Qini, AUUC, uplift at k) match scikit-uplift exactly. A
  separate script compares the S- and T-learners and class transformation with scikit-uplift, and
  the X-learner with CausalML. The libraries are used only for downloading data and for these
  cross-checks.

**2. A reproducible evaluation** (`uplift/pipeline`, `configs/`)
- Data: Criteo Uplift (about 14M customers in a randomized ad trial), Hillstrom (a real email
  experiment) and a synthetic dataset where the true effect is known.
- Stratified 70/30 split, tuning on the training part only, 5 random seeds, 95% bootstrap
  intervals and paired tests between models on the same customers.
- Every number in the reports is written by a script from saved results, never typed by hand.

**3. A web app for a shop owner** (`api/`, `uplift/shops`, `web/`)
- **Add a shop:** upload a past campaign; the app checks the data first and refuses to train when
  uplift can't be learned from it (no comparison group, too few rows, coupons that weren't random).
  Each shop gets its own X-learner.
- **Plan a campaign:** upload today's customer list, set a budget and the offer, and get who to send
  a discount to, who to skip and why, with expected profit compared with "send to likely buyers"
  and "send to everyone". Messy files (semicolons, Excel, odd column names, bad values) are
  handled and reported, never silently guessed.
- **Measure results:** a random share of the chosen customers is held back. After the campaign,
  uploading who bought gives the *measured* uplift and profit with 95% ranges. If the range
  includes zero, the app says "not clear yet" instead of claiming a win.
- **Accounts:** salted PBKDF2 passwords, hashed expiring tokens, lockout after repeated wrong
  passwords. The API makes sure each owner only sees their own shops.

![Plan a campaign: who gets a discount, compared with the usual ways](docs/media/plan.png)

![Results: what the discounts earned, measured against the held-back customers](docs/media/results.png)

## Results in short

Full tables with intervals are in [docs/REPORT.md](docs/REPORT.md).

- **Criteo, site visits:** the X-learner beats the likely-buyer model on uplift in the top 10% of
  customers, and the paired confidence interval for the difference stays above zero.
- **Criteo, purchases:** the likely-buyer model is as good or better. Here the customers the ads move
  most are mostly the likely buyers anyway. The report says this plainly rather than hiding it.
- **Hillstrom:** uplift models rank better than the response model, with wide intervals because
  the dataset is small.
- **Synthetic data:** used to check each learner against a known true effect (PEHE).

All of this is **offline evaluation on public randomized-trial data**. The "Demo store" shop on the
site is **simulated** and labelled as such; it shows how the method works, not real business results.

## Tech stack

Python, NumPy, pandas, LightGBM, FastAPI, pytest · React, Vite, Tailwind, Recharts ·
Docker, GitHub Actions · Vercel (site), Render (API), Supabase Storage (private data)

## How it fits together

```
web/ (React)  ->  api/main.py (FastAPI)  ->  uplift/shops   (checks, training, plans, results, accounts)
                                         ->  uplift/models  (S/T/X-learners, class transformation)
                                         ->  uplift/metrics (Qini, AUUC, bootstrap)
uplift/pipeline  ->  experiments, cross-checks and generated reports in docs/
```

| Folder | What's in it |
|---|---|
| `uplift/models` | the uplift learners and baselines |
| `uplift/metrics` | curves, ranking metrics, bootstrap intervals |
| `uplift/data` | dataset loaders and the stratified split |
| `uplift/pipeline` | experiment runner, cross-checks, report generators |
| `uplift/shops` | per-shop data checks, training, planning, results, accounts |
| `api/` | the FastAPI service the site talks to |
| `web/` | the React site |
| `batch/`, `bench/` | batch scoring and API latency benchmark |
| `configs/` | one YAML file per experiment |
| `tests/` | Python tests (the web app has its own in `web/`) |
| `docs/` | generated reports, methods, deployment guide, screenshots |

## Run it locally

```bash
pip install -r requirements.txt
python -m pytest -q                                   # tests, no downloads needed

uvicorn api.main:app --port 8000                      # the API
cd web && npm install && npm run dev                  # the site at http://localhost:5173
```

Reproduce the experiments (datasets download into `data/` on first use):

```bash
python -m uplift.pipeline.run_experiment configs/synthetic.yaml          # about a minute
python -m uplift.pipeline.run_experiment configs/hillstrom_visit.yaml
python -m uplift.pipeline.crosscheck configs/hillstrom_visit.yaml        # compare with scikit-uplift
python -m uplift.pipeline.staged_run configs/criteo_full_visit.yaml      # about 2 hours on 4 cores
python -m uplift.pipeline.export_web && python -m uplift.pipeline.report_final   # writes docs/REPORT.md
```

The full Criteo runs can also be done in Colab with `notebooks/criteo_full_colab.ipynb`.

Run the API in Docker:

```bash
docker build -t uplift-api .
docker run -p 8000:8000 uplift-api
```

CI (`.github/workflows/ci.yml`) runs the Python tests, a small end-to-end train and evaluate run,
the website's lint, tests and build, and a Docker build on every push.

## Limitations

- The models are only as good as the randomized data behind them. A shop without a past random test
  gets a suggestion to run one, not a model.
- Expected profit uses the shop's own order value, margin and discount settings; the measured
  results after a campaign are what actually count.
- The free hosting sleeps when idle and has little memory, so very large uploads are capped.
