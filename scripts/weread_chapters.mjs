import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const outDir = path.join(root, 'data', 'review', 'weread')
const bookId = '568797'
const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const res = await context.request.post('https://weread.qq.com/web/book/chapterInfos', {
  data: { bookIds: [bookId], synckeys: [0] },
  headers: { 'Content-Type': 'application/json' },
})
console.log('chapterInfos', res.status(), res.headers()['content-type'])
const data = await res.json()
fs.writeFileSync(path.join(outDir, 'chapter_infos.json'), JSON.stringify(data, null, 2), 'utf-8')
const chapters = data.data?.[0]?.updated || []
console.log('chapters', chapters.length)
for (const c of chapters) {
  console.log(c.chapterUid, c.chapterIdx, c.title, 'words', c.wordCount, 'tar', c.tar || '', 'files', (c.files || []).join(','))
}
const withTar = chapters.find((c) => c.tar)
if (withTar) {
  const r = await context.request.get(withTar.tar)
  console.log('tar status', r.status(), 'headers', JSON.stringify(r.headers()).slice(0, 500))
  const buf = await r.body()
  const p = path.join(outDir, 'sample_chapter.tar')
  fs.writeFileSync(p, buf)
  console.log('tar bytes', buf.length, 'saved', p, 'start', buf.slice(0, 80).toString('hex'), buf.slice(0, 80).toString('utf-8').replace(/[^\x20-\x7e]/g, '.'))
}
process.exit(0)
