"""CI sanity check on results/ci_smoke/results.json (written by run_experiment).

Fails the build if an uplift learner no longer beats random targeting on a
synthetic trial with a strong, known effect, which would mean a broken model
or metric rather than bad luck.
"""
import json
import sys
from pathlib import Path

res = json.loads(Path("results/ci_smoke/results.json").read_text())
models = res["models"]
random_qini = models["random"]["qini"]["estimate"]
failed = []
for name in ["s_learner", "t_learner", "x_learner"]:
    q = models[name]["qini"]["estimate"]
    print(f"{name}: qini {q:.4f} (random {random_qini:.4f})")
    if not q > random_qini + 0.05:
        failed.append(name)
sys.exit(f"uplift learners not beating random: {failed}" if failed else 0)
