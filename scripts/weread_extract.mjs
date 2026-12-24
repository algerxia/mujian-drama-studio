import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'

const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), '..')
const userDataDir = 'D:\\AI\\chrome-weread-profile'
const url = 'https://weread.qq.com/web/reader/0473270058addd047f1f76akc20321001cc20ad4d76f5ae'
const context = await chromium.launchPersistentContext(userDataDir, {
  executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  headless: true,
  args: ['--profile-directory=Profile 3', '--no-first-run', '--no-default-browser-check', '--lang=zh-CN'],
  viewport: { width: 1280, height: 1000 },
  locale: 'zh-CN',
})
const page = context.pages()[0] || await context.newPage()
await page.goto(url, { waitUntil: 'networkidle', timeout: 60000 }).catch((e) => console.log('goto error', e.message))
await page.waitForTimeout(3000)
console.log('TITLE', await page.title())
console.log('URL', page.url())
const bodyText = await page.locator('body').innerText().catch(() => '')
console.log('body chars', bodyText.length)
console.log(bodyText.slice(0, 1500))
fs.mkdirSync(path.join(root, 'data', 'review', 'weread'), { recursive: true })
fs.writeFileSync(path.join(root, 'data', 'review', 'weread', 'page.html'), await page.content(), 'utf-8')
fs.writeFileSync(path.join(root, 'data', 'review', 'weread', 'body.txt'), bodyText, 'utf-8')
const cookies = await context.cookies('https://weread.qq.com')
console.log('weread cookies', cookies.map((c) => `${c.name}(len=${(c.value || '').length})`).join(', '))
await context.close()
