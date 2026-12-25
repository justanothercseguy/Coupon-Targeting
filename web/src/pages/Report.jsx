import { useData, fmt, pts } from '../lib/data.js'
import { H1, Loading } from '../components/ui.jsx'

export default function Report() {
  const { data, error } = useData('proof')
  if (!data) return <Loading error={error} />
  const v = data.criteo_full_visit, c = data.criteo_full_conversion, h = data.hillstrom_visit_seeds
  const pv = v.paired.x_learner_minus_response, pc = c.paired.x_learner_minus_response
  return (
    <article className="prose max-w-3xl space-y-4 text-[15px] leading-relaxed">
      <H1>Technical report</H1>
      <h2 className="text-lg font-semibold">Problem</h2>
      <p>A buy-likelihood model ranks customers by P(buy) and wastes coupons on people who would buy anyway. Uplift modelling
        estimates how much a coupon changes each customer's probability of buying: the conditional average treatment effect.
        No one is observed both with and without a coupon, so models are trained and evaluated on randomized experiments.</p>
      <h2 className="text-lg font-semibold">Method</h2>
      <p>S-, T- and X-learners and class transformation were implemented from scratch on LightGBM, tuned on a validation slice of
        the training data, and evaluated on held-out test sets over 5 random splits. Metrics (Qini, AUUC, uplift at k, deciles,
        bootstrap intervals) were also written from scratch and match scikit-uplift exactly.</p>
      <h2 className="text-lg font-semibold">Results</h2>
      <ul className="list-disc pl-5">
        <li>Criteo visits: in the top 10%, the X-learner found {pts(pv.uplift_at_10.diff)} more real uplift than buy-likelihood targeting
          ({pts(pv.uplift_at_10.a)} vs {pts(pv.uplift_at_10.b)}; 95% CI of the gap {pts(pv.uplift_at_10.diff_ci_low)} to {pts(pv.uplift_at_10.diff_ci_high)}).
          Beyond the top 20% the rankings converge.</li>
        <li>Criteo purchases: buy-likelihood targeting is slightly better (Qini gap {fmt(pc.qini.diff)}, CI {fmt(pc.qini.diff_ci_low)} to {fmt(pc.qini.diff_ci_high)}).
          On Criteo, the people the ads move most are largely the likely buyers.</li>
        <li>Hillstrom: every uplift model beats buy-likelihood (X-learner Qini {fmt(h.models.x_learner.qini.mean)} vs {fmt(h.models.response.qini.mean)}).</li>
      </ul>
      <h2 className="text-lg font-semibold">Limitations</h2>
      <ul className="list-disc pl-5">
        <li>Offline evaluation only; Criteo is an ad experiment, not a coupon one, and its features are anonymised.</li>
        <li>Money figures are simulated under stated assumptions.</li>
        <li>Segments (persuadable, sure thing…) are estimates; no individual's group can be observed.</li>
        <li>A live system would face drift, changing coupon values and novelty effects; the random holdout is how they would be caught.</li>
      </ul>
      <h2 className="text-lg font-semibold">Next steps</h2>
      <p>DR- or R-learner, multi-treatment uplift on Hillstrom (men's vs women's email), and a deployed API.</p>
    </article>)
}
