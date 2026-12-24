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

function shardPath(uid, shard) {
  return path.join(outBase, String(uid), `${shard}.txt`)
}
function hasAll(uid) {
  return ['e_0', 'e_1', 'e_3'].every((s) => fs.existsSync(shardPath(uid, s)))
}

for (const ch of chapters) {
  const uid = ch.chapterUid
  if (hasAll(uid)) {
    console.log('SKIP', uid, ch.title)
    continue
  }
  const chapterUrl = `https://weread.qq.com/web/reader/${bookEnc}k${E(uid)}`
  const page = await context.newPage()
  const seen = new Set()
  let resolveAll
  const allPromise = new Promise((res) => { resolveAll = res })
  page.on('response', async (r) => {
    try {
      const m = r.url().match(/\/web\/book\/chapter\/(e_[013])$/)
      if (!m) return
      const post = r.request().postData() || ''
      let c = ''
      try { c = JSON.parse(post).c || '' } catch {}
      const targetUid = cMap[c]
      if (!targetUid) return
      const body = await r.text()
      const dir = path.join(outBase, String(targetUid))
      fs.mkdirSync(dir, { recursive: true })
      fs.writeFileSync(shardPath(targetUid, m[1]), body, 'utf-8')
      if (targetUid === uid) {
        seen.add(m[1])
        if (['e_0', 'e_1', 'e_3'].every((s) => seen.has(s))) resolveAll()
      }
    } catch {}
  })
  console.log('LOAD', uid, ch.title, chapterUrl)
  await page.goto(chapterUrl, { waitUntil: 'domcontentloaded', timeout: 45000 }).catch((e) => console.log('goto err', uid, e.message.slice(0, 100)))
  await Promise.race([allPromise, new Promise((r) => setTimeout(r, 12000))])
  console.log('  shards', [...seen].sort().join(','), 'complete', ['e_0', 'e_1', 'e_3'].every((s) => seen.has(s)))
  await page.close().catch(() => {})
}
const missing = chapters.filter((c) => !hasAll(c.chapterUid))
console.log('MISSING', missing.map((c) => [c.chapterUid, c.title]))
process.exit(0)
