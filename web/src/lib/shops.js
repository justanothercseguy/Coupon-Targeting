import { useEffect, useSyncExternalStore } from 'react'
import { apiFetch, json } from './api.js'

// Which shop is selected. Kept in localStorage so it survives reloads, and shared by
// every component through a tiny subscribe/notify store.
const KEY = 'uplift.shop'
const listeners = new Set()
const subscribe = (fn) => { listeners.add(fn); return () => listeners.delete(fn) }
export function setSelectedShop(id) {
  localStorage.setItem(KEY, id)
  listeners.forEach((fn) => fn())
}
export function useSelectedShop() {
  return useSyncExternalStore(subscribe, () => localStorage.getItem(KEY))
}

// The list of shops from the API, shared by every component (the side-menu switcher,
// the Shops page, the scoring page). `reload` after adding a shop updates all of them.
let list = { shops: null, error: null }
const listListeners = new Set()
function loadShops() {
  apiFetch('/shops').then(json)
    .then((shops) => { list = { shops, error: null } }, (error) => { list = { shops: list.shops, error } })
    .finally(() => listListeners.forEach((fn) => fn()))
}
export function resetShops() { list = { shops: null, error: null }; listListeners.forEach((fn) => fn()) }
export function useShops() {
  const state = useSyncExternalStore((fn) => { listListeners.add(fn); return () => listListeners.delete(fn) }, () => list)
  useEffect(() => { if (!list.shops && !list.error) loadShops() }, [])
  return { ...state, reload: loadShops }
}

// The selected shop, falling back to the first one if nothing (or a deleted shop) is selected.
export function useCurrentShop() {
  const { shops, error } = useShops()
  const selected = useSelectedShop()
  const shop = shops?.find((s) => s.id === selected) ?? shops?.[0] ?? null
  return { shops, shop, error }
}

export const TRUST = {
  reliable: { label: 'Reliable', cls: 'bg-[#0aac23]/15 text-[#5fd36f]' },
  weak: { label: 'Weak evidence', cls: 'bg-[#dc3c3d]/15 text-[#f08a8a]' },
}
