import { TYPES } from '../components/types.jsx'

// A short explanation for a shop owner: what the tool decides and why it can be trusted.

const STEPS = [
  ['Learn from a past campaign', 'Upload a campaign where some customers got a discount at random and others didn\'t. Comparing similar customers with and without the discount shows what the discount really changed.'],
  ['Check the data first', 'If nobody was held back, there are too few customers, or the discount went to hand-picked people, the tool refuses to train and suggests a small random test instead. A confident wrong answer costs more than no answer.'],
  ['Plan the next campaign', 'For each customer on today\'s list it estimates their chance to buy with and without a discount, and sends the discount only where the extra orders pay for it.'],
  ['Measure what really happened', 'A random few of the chosen customers are held back (no discount). After the campaign, upload who bought: comparing the two groups shows what the discounts actually earned, with a 95% range. That result is measured, not estimated, and it tells you whether to keep trusting the plan.'],
]

export default function HowItWorks() {
  return (
    <div className="max-w-3xl space-y-8">
      <div>
        <h1 className="text-3xl font-semibold">How it works</h1>
        <p className="mt-2 text-muted">Most shops send discounts to the customers most likely to buy. Many of them would have
          bought anyway, so the discount just gives margin away. This tool asks a different question: <b className="text-ink">how
          much does the discount change this customer's chance of buying?</b></p>
      </div>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Four kinds of customer</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {Object.values(TYPES).map((t) => (
            <div key={t.label} className="rounded-xl border border-line bg-panel p-4">
              <div className="flex items-center gap-2 font-medium">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: t.color }} aria-hidden="true" />{t.label}</div>
              <p className="mt-1 text-sm text-muted">{t.help}.</p>
            </div>))}
        </div>
        <p className="mt-3 text-sm text-muted">Only "worth a discount" customers make you money. Nobody is ever seen both with and
          without a discount, so a customer's type is an estimate, not a fact.</p>
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Four steps</h2>
        <ol className="space-y-3">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="flex gap-3 rounded-xl border border-line bg-panel p-4">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent text-sm font-semibold text-accent-ink">{i + 1}</span>
              <div><div className="font-medium">{title}</div><p className="mt-1 text-sm text-muted">{text}</p></div>
            </li>))}
        </ol>
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Is it worth sending?</h2>
        <p className="rounded-xl border border-line bg-panel p-4 text-sm tabular-nums">
          expected gain = extra orders × order value × margin − discount paid on every discounted order − cost of contacting
        </p>
        <p className="mt-2 text-sm text-muted">The discount is paid by everyone who uses it, including people who would have bought
          anyway. That's why a customer can be likely to buy and still not be worth a discount.</p>
      </section>

      <section className="text-sm text-muted">
        <h2 className="mb-2 text-lg font-semibold text-ink">Where the numbers come from</h2>
        <p>The demo store is simulated (no public data records browsing, carts and past coupons together with random discounts),
          and is labelled as such. The method itself was tested on real randomized experiments (Criteo, 14 million users;
          Hillstrom, 64,000 customers); that evidence is in the project's docs/evidence.html. Money figures on plans are
          estimates; the Results page shows measured ones from your own campaigns.</p>
        <p className="mt-2">Your shops, customer lists, plans and results are stored on the computer running the service and only
          shown to your account. The two example shops are shared by everyone.</p>
      </section>
    </div>)
}
