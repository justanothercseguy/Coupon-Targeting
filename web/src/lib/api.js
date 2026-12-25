// The live scoring API. Set VITE_API_URL at build time for a deployed API;
// an empty value means "same domain as the site".
export const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
