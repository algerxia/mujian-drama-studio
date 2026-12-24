import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import crypto from 'node:crypto'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const info = JSON.parse(fs.readFileSync(path.join(root, 'data/review/weread2/chapter_infos.json'), 'utf-8'))
const chapters = info.data[0].updated
const bookEnc = '04c32e00813ab75e0g01180f'
const outBase = path.join(root, 'data/review/weread2/shards_by_c')
fs.mkdirSync(outBase, { recursive: true })

function E(value) {
  const s = String(value)
  const h = crypto.createHash('md5').update(s).digest('hex')
  let result = h.slice(0, 3)
  const chunks = []
  let typeFlag
  if (/^\d+$/.test(s)) {
    typeFlag = '3'
    for (let i = 0; i < s.length; i += 9) chunks.push(BigInt(s.slice(i, i + 9)).toString(16))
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

const cMap = {}
for (const ch of chapters) cMap[E(ch.chapterUid)] = ch.chapterUid
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = await context.newPage()
const client = await context.newCDPSession(page)
await client.send('Network.enable')
await client.send('Network.setCacheDisabled', { cacheDisabled: true })
const collected = new Map()
page.on('response', async (r) => {
  try {
    const m = r.url().match(/\/web\/book\/chapter\/(e_[013])$/)
    if (!m) return
    const post = r.request().postData() || ''
    let c = ''
    try { c = JSON.parse(post).c || '' } catch {}
    if (!c) return
    const uid = cMap[c] || `c_${c}`
    const body = await r.text()
    if (!collected.has(uid)) collected.set(uid, {})
    if (!collected.get(uid)[m[1]]) collected.get(uid)[m[1]] = body
  } catch {}
})

for (const ch of chapters) {
  const uid = ch.chapterUid
  const chapterUrl = `https://weread.qq.com/web/reader/${bookEnc}k${E(uid)}`
  console.log('=== load', uid, ch.title)
  await page.goto(chapterUrl, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch((e) => console.log('goto err', e.message))
  await page.waitForTimeout(1800)
}
await page.waitForTimeout(3000)
let complete = 0
for (const [uid, shards] of collected) {
  const dir = path.join(outBase, String(uid))
  fs.mkdirSync(dir, { recursive: true })
  for (const [name, body] of Object.entries(shards)) fs.writeFileSync(path.join(dir, `${name}.txt`), body, 'utf-8')
  const ok = ['e_0', 'e_1', 'e_3'].every((x) => shards[x])
  if (ok) complete += 1
  console.log(ok ? 'OK' : 'PARTIAL', uid, Object.keys(shards), Object.fromEntries(Object.entries(shards).map(([k, v]) => [k, v.length])))
}
console.log('TOTAL', collected.size, 'complete', complete, 'chapters', chapters.length)
const missing = chapters.filter((c) => !collected.has(c.chapterUid) || !['e_0', 'e_1', 'e_3'].every((x) => collected.get(c.chapterUid)[x]))
console.log('MISSING', missing.map((c) => [c.chapterUid, c.title]))
await page.close()
process.exit(0)
