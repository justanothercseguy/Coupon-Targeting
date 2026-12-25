// Records docs/media/demo.mp4: an 80-second tour of the website.
// Needs: the site on :4173 (cd web && npm run build && npx vite preview), the API on :8000,
// Chrome, ffmpeg, and puppeteer-core (npm i -D puppeteer-core). Then:
//   node scripts/record_demo.mjs && ffmpeg -i /tmp/video/demo.webm -c:v libx264 -crf 23 -pix_fmt yuv420p docs/media/demo.mp4
import puppeteer from 'puppeteer-core'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const b = await puppeteer.launch({ executablePath: '/usr/bin/google-chrome', args: ['--no-sandbox'], defaultViewport: { width: 1280, height: 800 } })
const p = await b.newPage()
// A visible cursor, so viewers can see what is clicked.
const cursor = () => {
  const add = () => {
    if (document.getElementById('demo-cursor')) return
    const c = document.createElement('div'); c.id = 'demo-cursor'
    c.style.cssText = 'position:fixed;z-index:99999;width:18px;height:18px;border-radius:50%;background:rgba(220,60,40,.55);border:2px solid #fff;pointer-events:none;transform:translate(-50%,-50%);left:-50px;top:-50px;transition:left .05s,top .05s'
    document.body.appendChild(c)
    addEventListener('mousemove', (e) => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px' })
  }
  document.readyState === 'loading' ? addEventListener('DOMContentLoaded', add) : add()
}
await p.evaluateOnNewDocument(cursor)
let mx = 640, my = 400
const moveTo = async (x, y, steps = 25) => { await p.mouse.move(x, y, { steps }); mx = x; my = y }
const clickText = async (text, sel = 'button') => {
  const els = await p.$$(sel)
  for (const e of els) {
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
await p.goto('http://localhost:4173/#/', { waitUntil: 'networkidle0' })
const rec = await p.screencast({ path: '/tmp/video/demo.webm' })
await sleep(2500)
await clickText('Run campaign'); await sleep(5000)
await moveTo(300, 700); await sleep(2500); await moveTo(950, 700); await sleep(2500)
await scroll(450, 2000); await sleep(5000)
await clickText('Run again'); await sleep(4500)
await scroll(-1000, 1000)
// Beat the model
await clickText('Beat the model', 'a'); await sleep(2500)
await clickText('Web'); await sleep(2000)
await clickText('Urban'); await sleep(2500)
await scroll(300, 1200); await sleep(4000)
await scroll(-300, 800)
// Proof
await clickText('Proof', 'a'); await sleep(3000)
await moveTo(700, 550); await sleep(2000)
await scroll(650, 2500); await sleep(4000)
await scroll(700, 2500); await sleep(3500)
await scroll(-2000, 1000)
// Score
await clickText('Score a customer', 'a'); await sleep(2000)
await clickText('Score'); await sleep(4000)
// How it's built
await clickText("How it's built", 'a'); await sleep(5000)
await scroll(300, 1200); await sleep(3000)
await rec.stop()
await b.close()
