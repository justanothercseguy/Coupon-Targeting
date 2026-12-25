// Records the README media from the running site:
//   docs/media/{dashboard,plan,check-customer,shops}.png  (screenshots)
//   docs/media/demo.mp4                                    (~2-minute tour)
// Needs: the site (npx vite) and the API (uvicorn api.main:app --port 8000) running,
// a Chrome or Edge browser, ffmpeg, and puppeteer-core:
//   npm i --no-save puppeteer-core ffmpeg-static     (ffmpeg-static only if ffmpeg isn't installed)
//   node scripts/record_demo.mjs
// Settings (environment variables): SITE (default http://localhost:5173), BROWSER (path to
// chrome/msedge), FFMPEG (path to ffmpeg), OUT (default docs/media).
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import puppeteer from 'puppeteer-core'

const SITE = process.env.SITE ?? 'http://localhost:5173'
const OUT = process.env.OUT ?? 'docs/media'
const BROWSERS = [process.env.BROWSER, '/usr/bin/google-chrome',
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].filter(Boolean)
const browserPath = BROWSERS.find((p) => existsSync(p))
if (!browserPath) throw new Error('No Chrome or Edge found: set BROWSER to its path')
let ffmpeg = process.env.FFMPEG
if (!ffmpeg) { try { ffmpeg = (await import('ffmpeg-static')).default } catch { ffmpeg = 'ffmpeg' } }

mkdirSync(OUT, { recursive: true })
const webm = join(tmpdir(), 'uplift-demo.webm')
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const b = await puppeteer.launch({ executablePath: browserPath, args: ['--no-sandbox'], defaultViewport: { width: 1440, height: 860 } })
const p = await b.newPage()

// A visible cursor, so viewers can see what is clicked.
await p.evaluateOnNewDocument(() => {
  const add = () => {
    if (document.getElementById('demo-cursor')) return
    const c = document.createElement('div'); c.id = 'demo-cursor'
    c.style.cssText = 'position:fixed;z-index:99999;width:18px;height:18px;border-radius:50%;background:rgba(245,184,0,.6);border:2px solid #fff;pointer-events:none;transform:translate(-50%,-50%);left:-50px;top:-50px;transition:left .05s,top .05s'
    document.body.appendChild(c)
    addEventListener('mousemove', (e) => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px' })
  }
  document.readyState === 'loading' ? addEventListener('DOMContentLoaded', add) : add()
})
const moveTo = (x, y, steps = 25) => p.mouse.move(x, y, { steps })
const clickText = async (text, sel = 'button') => {
  for (const e of await p.$$(sel)) {
    if ((await e.evaluate((n) => n.textContent.trim())) === text) {
      const bb = await e.boundingBox(); await moveTo(bb.x + bb.width / 2, bb.y + bb.height / 2); await sleep(250); await e.click(); return
    }
  }
  throw new Error('not found: ' + text)
}
const scroll = async (dy, ms = 1500) => {
  const n = Math.round(ms / 30)
  for (let i = 0; i < n; i++) { await p.evaluate((d) => scrollBy(0, d), dy / n); await sleep(30) }
}

// Screenshots first (no cursor in view).
await p.goto(`${SITE}/#/`, { waitUntil: 'networkidle0' }); await sleep(1500)
await p.screenshot({ path: join(OUT, 'dashboard.png') })
await p.goto(`${SITE}/#/plan`, { waitUntil: 'networkidle0' }); await sleep(1000)
await clickText('Use a sample list'); await sleep(800)
await p.type('input[placeholder="no limit"]', '300')
await clickText('Make the plan'); await sleep(5000)
await p.screenshot({ path: join(OUT, 'plan.png'), fullPage: true })
await p.goto(`${SITE}/#/new-customer`, { waitUntil: 'networkidle0' }); await sleep(1500)
await p.screenshot({ path: join(OUT, 'check-customer.png') })
await p.goto(`${SITE}/#/shops`, { waitUntil: 'networkidle0' }); await sleep(1000)
await p.screenshot({ path: join(OUT, 'shops.png') })

// The tour.
await p.goto(`${SITE}/#/`, { waitUntil: 'networkidle0' }); await sleep(1000)
const rec = await p.screencast({ path: webm, ffmpegPath: ffmpeg })
await sleep(3000)
await moveTo(700, 300); await sleep(1500)
await scroll(450, 2000); await sleep(3000)
await scroll(550, 2000); await sleep(3000)
await scroll(-1000, 800)
// Plan a campaign with a sample customer list
await clickText('Plan a campaign', 'a'); await sleep(2500)
await clickText('Use a sample list'); await sleep(1500)
const budget = await p.$('input[placeholder="no limit"]')
{ const bb = await budget.boundingBox(); await moveTo(bb.x + 40, bb.y + bb.height / 2) }
await budget.click(); await p.keyboard.type('300', { delay: 120 }); await sleep(800)
await clickText('Make the plan'); await sleep(5000)
await scroll(500, 2000); await sleep(3500)
await scroll(450, 1500); await sleep(3000)
await clickText('Skip (1,700)'); await sleep(2500)
await scroll(-1000, 900)
// Check one customer
await clickText('Check one customer', 'a'); await sleep(3000)
await clickText('Loyal full-price buyer'); await sleep(3000)
await clickText('Unhappy returner'); await sleep(3000)
await clickText('Cart abandoner'); await sleep(3000)
// Shops: add a shop from the example file
await clickText('Shops', 'a'); await sleep(2500)
await clickText('Use the example file'); await sleep(2500)
await scroll(500, 1500); await sleep(1500)
await clickText('Check data and train'); await sleep(9000)
await scroll(400, 1200); await sleep(3000)
await scroll(-1200, 800)
// How it works
await clickText('How it works', 'a'); await sleep(3000)
await scroll(600, 2500); await sleep(3000)
await rec.stop()
await b.close()

const mp4 = join(OUT, 'demo.mp4')
rmSync(mp4, { force: true })
execFileSync(ffmpeg, ['-loglevel', 'error', '-i', webm, '-vf', 'scale=1280:-2', '-c:v', 'libx264', '-crf', '26',
  '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', mp4])
rmSync(webm, { force: true })
console.log('wrote', OUT, mp4)
