import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const outDir = path.join(root, 'data', 'review', 'weread', 'tar')
fs.mkdirSync(outDir, { recursive: true })
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const bookId = '568797'
const infoRes = await context.request.post('https://weread.qq.com/web/book/chapterInfos', {
  data: { bookIds: [bookId], synckeys: [0] }, headers: { 'Content-Type': 'application/json' },
})
const info = await infoRes.json()
fs.writeFileSync(path.join(root, 'data/review/weread/chapter_infos.json'), JSON.stringify(info, null, 2), 'utf-8')
const chapters = info.data?.[0]?.updated || []
for (const c of chapters) {
  let url = c.tar
  if (!url) url = `https://res.weread.qq.com/wrco/tar_CB_${bookId}_${c.chapterIdx}`
  const r = await context.request.get(url)
  console.log(c.chapterUid, c.chapterIdx, c.title, r.status(), r.headers()['content-type'], r.headers()['content-length'], url)
  if (r.ok()) {
    const buf = await r.body()
    fs.writeFileSync(path.join(outDir, `${String(c.chapterIdx).padStart(2, '0')}_${c.chapterUid}.tar`), buf)
  }
}
process.exit(0)
