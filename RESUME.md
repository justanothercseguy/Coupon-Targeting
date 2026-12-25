# Status (23 Dec 2026)

All training runs are finished. Results: `docs/RESULTS_FULL.md` (generated from
`results/*/summary.json`). Nothing needs resuming.

To reproduce any run (finished stages are skipped, so it is safe to re-run):

    python -m uplift.pipeline.staged_run configs/criteo_full_conversion.yaml
    python -m uplift.pipeline.staged_run configs/criteo_full_visit.yaml
    python -m uplift.pipeline.staged_run configs/hillstrom_visit_seeds.yaml
    python -m uplift.pipeline.staged_run configs/synthetic_seeds.yaml
    python -m uplift.pipeline.report_staged

Or open `notebooks/criteo_full_colab.ipynb` in Colab and Run all.
Time on 4 CPU cores: about 2 h per Criteo outcome (tuning + 5 seeds).

Paired CI + business layer: `python -m uplift.pipeline.dump_scores <config>` then
`python -m uplift.pipeline.business_report configs/criteo_full_visit.yaml configs/criteo_full_conversion.yaml`
(writes docs/BUSINESS.md).

Next milestones: M3 leftovers (METHODS.md, CausalML X-learner cross-check),
M4 business layer (budget optimiser, profit curves, wasted coupons).
