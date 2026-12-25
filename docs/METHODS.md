# Methods, in plain words

Notes for explaining the project. Results live in [REPORT.md](REPORT.md) (generated);
this file explains *why* things are done the way they are and points to the code.

## 1. Why "who will buy" is the wrong target

A buy-likelihood model answers "how likely is this person to buy?". A coupon only earns
money if it *changes* the answer. Someone with a 90% chance of buying anyway gets a discount
for nothing. The right target is the **uplift**, or conditional average treatment effect:

    uplift(x) = P(buy | coupon, x) − P(buy | no coupon, x)

## 2. The four groups

| | Buys without coupon | Doesn't buy without coupon |
|---|---|---|
| **Buys with coupon** | Sure thing (coupon wasted) | **Persuadable** (the only group worth paying for) |
| **Doesn't buy with coupon** | **Sleeping dog** (contact makes it worse) | Lost cause (coupon wasted) |

Sleeping dogs matter because a buy-likelihood model often ranks them highly (they are good
customers) while contacting them *loses* sales. Only an uplift model can push them down the list.
The API's segment labels are estimates from the model, never observations
(`uplift/serving.py: score_frame`).

## 3. Why we can't see individual uplift, and why randomized data fixes evaluation

Each customer is either sent a coupon or not, never both, so their individual uplift is never
observed (the "fundamental problem of causal inference"). But in a **randomized** experiment the
treated and control groups are alike on average, so for any *group* of customers,
"treated response rate − control response rate" is an unbiased estimate of that group's
average uplift. Every evaluation metric here is built on that one fact.

Synthetic data (`uplift/data/datasets.py: make_synthetic`) is the one place where the true
individual uplift is known, which is how PEHE (root mean squared error against the true
effect) checks that the estimators are right, not just ranked well.

## 4. The learners (`uplift/models/`)

All use LightGBM as the base model; the uplift logic is written by hand.

- **S-learner** (`s_learner.py`): one model with the treatment flag as a feature; uplift =
  prediction with flag 1 − prediction with flag 0. Simple and stable, but the trees can ignore
  the flag when the effect is small, which shrinks the uplift towards zero.
- **T-learner** (`t_learner.py`): one model for treated, one for control; uplift = difference.
  No shrinkage, but each model has its own errors and the difference amplifies the noise,
  especially for the small control group.
- **X-learner** (`x_learner.py`): (1) fit the T-learner's two outcome models; (2) for each
  treated customer impute an effect `y − μ0(x)`, for each control customer `μ1(x) − y`, and fit
  a regression model on each; (3) blend them as `e·τ0(x) + (1−e)·τ1(x)`, where `e` is the
  treated share (known, 0.85 on Criteo, because the experiment was randomized). The weight
  leans on the effect model learned from the *larger* group, which is why the X-learner suits
  unbalanced experiments like Criteo's 85/15.
- **Class transformation** (`class_transformation.py`): label z = 1 when (treated and bought)
  or (control and didn't buy); then uplift = 2·P(z=1) − 1. That identity only holds when
  treated and control are 50/50, so each row is weighted 0.5/p (treated) or 0.5/(1−p)
  (control). This is why it differs slightly from scikit-uplift, which assumes 50/50.

## 5. Reading a Qini curve (`uplift/metrics/curves.py`)

Sort customers by predicted uplift, best first. For the top *n*:

    Qini(n) = Y_t(n) − Y_c(n) · N_t(n) / N_c(n)

that is, treated buyers minus control buyers scaled up to the treated group's size: the number
of **extra** purchases the treatment caused among the people you targeted. A perfect model
rises steeply then flattens; random targeting is the straight line from 0 to the final
value. The **Qini coefficient** is the area between the model's curve and the random line,
divided by the same area for the perfect ordering (`normalised_area`), so 0 means random and 1
means perfect. AUUC does the same with the uplift curve. Tied scores are kept together so the
numbers match scikit-uplift exactly (`tests/test_metrics.py`).

**Uplift in the top k%** is simply treated rate − control rate among the top k%; it is the
easiest number to explain and the one a fixed budget actually depends on.

## 6. Uncertainty (`uplift/metrics/bootstrap.py`)

- **Poisson bootstrap:** every customer gets a random weight from Poisson(1) instead of
  resampling rows; with millions of rows this is equivalent and much faster, because the
  sort order never changes (scores are sorted once and reused).
- **Paired bootstrap:** to compare two models, both are scored on the *same* resampled
  customers, and the interval is for the difference itself. This is much tighter than
  comparing two separate intervals, because the shared noise cancels.
- **Seeds:** every result is repeated on 5 random train/test splits and retrainings; the
  report gives mean ± sd.

## 7. Why `treatment` and not `exposure` on Criteo

`treatment` was randomly assigned. `exposure` (whether the ad was actually shown) happened
afterwards and depends on user behaviour, so comparing exposed with not-exposed users is no
longer a randomized comparison. Using `treatment` is the intent-to-treat effect: the effect of
*deciding* to target someone, which is exactly the decision the model makes.

## 8. Why keep a holdout after launch

Once only high-uplift customers get coupons there is no longer a fair comparison group, so the
real effect can no longer be measured. A small random holdout (5%, chosen by a hash of the
customer id in `batch/score_all.py: in_holdout`, so it is stable between runs) never gets a
coupon; comparing it with targeted customers of the same score keeps measuring real uplift
and catches a model that has stopped working.

## 9. What could go wrong in production

- **Drift:** customers and seasons change; the features the model learned from stop meaning
  the same thing. Watch the holdout gap and retrain.
- **Changing coupon values:** the model learned the effect of *this* treatment; a different
  discount has a different effect.
- **Novelty effects:** early responses to a new campaign can fade.
- **Feedback loops:** after launch, new training data is no longer randomized, except the
  holdout, which is another reason to keep it.

## 10. Honesty rules followed

- Test sets are never used for tuning (tuning uses a validation slice of the training part).
- Every number in the docs and on the website is written by a script from results files.
- Money figures are simulated under stated assumptions and labelled as such.
