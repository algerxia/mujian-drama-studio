import { chromium } from 'playwright-core'

const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = context.pages().find((p) => p.url().includes('weread.qq.com')) || await context.newPage()
const client = await context.newCDPSession(page)
await client.send('Network.enable')
const events = []
client.on('Network.requestWillBeSent', (e) => {
  const u = e.request.url
  if (u.includes('/web/book/chapter/')) {
    events.push({
      url: u,
      method: e.request.method,
      postData: (e.request.postData || '').slice(0, 600),
      initiator: e.initiator,
    })
  }
})
await page.reload({ waitUntil: 'networkidle', timeout: 60000 }).catch((e) => console.log('reload err', e.message))
await page.waitForTimeout(5000)
console.log('events', events.length)
for (const e of events) console.log(JSON.stringify(e).slice(0, 2000))
process.exit(0)
