import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import crypto from 'node:crypto'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const info = JSON.parse(fs.readFileSync(path.join(root, 'data/review/weread/chapter_infos.json'), 'utf-8'))
const chapters = info.data[0].updated
const bookId = '568797'
const bookEnc = '0473270058addd047f1f76a'
const outBase = path.join(root, 'data/review/weread/shards')
fs.mkdirSync(outBase, { recursive: true })

function E(value) {
  const s = String(value)
  const h = crypto.createHash('md5').update(s).digest('hex')
  let result = h.slice(0, 3)
  const chunks = []
  let typeFlag
  if (/^\d+$/.test(s)) {
    typeFlag = '3'
    for (let i = 0; i < s.length; i += 9) {
      const part = BigInt(s.slice(i, i + 9))
      chunks.push(part.toString(16))
    }
  } else {
    typeFlag = '4'
    chunks.push(Buffer.from(s).toString('hex'))
  }
  result += typeFlag + '2' + h.slice(-2)
  chunks.forEach((chunk, idx) => {
    result += chunk.length.toString(16).padStart(2, '0') + chunk
    if (idx < chunks.length - 1) result += 'g'
  })
  if (result.length < 20) result += h.slice(0, 20 - result.length)
  result += crypto.createHash('md5').update(result).digest('hex').slice(0, 3)
  return result
}

console.log('bookEnc', E(bookId), bookEnc)
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
// Use a fresh page and a CDP session with cache disabled.
const page = await context.newPage()
const client = await context.newCDPSession(page)
await client.send('Network.enable')
await client.send('Network.setCacheDisabled', { cacheDisabled: true })

for (const ch of chapters) {
  const uid = ch.chapterUid
  const chapterUrl = `https://weread.qq.com/web/reader/${bookEnc}k${E(uid)}`
  const dir = path.join(outBase, String(uid))
  fs.mkdirSync(dir, { recursive: true })
  const collected = {}
  const onResponse = async (r) => {
    const u = r.url()
    const m = u.match(/\/web\/book\/chapter\/(e_[013])$/)
    if (!m) return
    try {
      const body = await r.text()
      collected[m[1]] = body
    } catch {}
  }
  page.on('response', onResponse)
  console.log('=== chapter', uid, ch.title, 'url', chapterUrl)
  await page.goto(chapterUrl, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch((e) => console.log('goto err', e.message))
  const t0 = Date.now()
  while (Date.now() - t0 < 25000) {
    if (collected.e_0 && collected.e_1 && collected.e_3) break
    await new Promise((r) => setTimeout(r, 500))
  }
  page.off('response', onResponse)
  console.log('  title', await page.title().catch(() => ''), 'shards', Object.keys(collected), 'sizes', Object.fromEntries(Object.entries(collected).map(([k, v]) => [k, v.length])))
  for (const [k, v] of Object.entries(collected)) fs.writeFileSync(path.join(dir, `${k}.txt`), v, 'utf-8')
}
await page.close()
process.exit(0)
