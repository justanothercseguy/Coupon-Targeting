// The four customer types, in shop language. Colour = meaning (good / wasted / harmful)
// and is always shown together with the label.
export const TYPES = {
  persuadable: { label: 'Worth a discount', color: 'var(--good)', help: 'buys because of the discount' },
  sure_thing: { label: 'Would buy anyway', color: '#8a857a', help: 'a discount only gives margin away' },
  lost_cause: { label: 'Unlikely either way', color: '#4a453b', help: 'a discount doesn\'t change much' },
  sleeping_dog: { label: 'Better left alone', color: 'var(--critical)', help: 'contact may put them off' },
}
// The plan API returns labels; map them back to keys for colours.
export const TYPE_BY_LABEL = Object.fromEntries(Object.entries(TYPES).map(([k, t]) => [t.label, k]))

export function TypeTag({ type }) {
  const t = TYPES[type] ?? TYPES[TYPE_BY_LABEL[type]]
  if (!t) return null
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-md bg-panel2 px-2 py-0.5 text-xs">
      <span className="h-2 w-2 rounded-full" style={{ background: t.color }} aria-hidden="true" />{t.label}
    </span>)
}
