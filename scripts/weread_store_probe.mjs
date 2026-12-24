import { chromium } from 'playwright-core'

const browser = await chromium.connectOverCDP('http://127.0.0.1:9222')
const context = browser.contexts()[0]
const page = context.pages().find((p) => p.url().includes('weread.qq.com')) || await context.newPage()
const info = await page.evaluate(() => {
  const out = {}
  const els = [...document.querySelectorAll('*')].filter((e) => e.__vue__).slice(0, 20)
  out.vueEls = els.map((e) => ({ tag: e.tagName, id: e.id, cls: e.className }))
  const el = els[0]
  if (!el) return out
  let vm = el.__vue__
  out.vmKeys = Object.keys(vm).filter((k) => k.startsWith('__vue')).slice(0, 10)
  out.rootStore = !!vm.$store
  const store = vm.$store
  if (!store) return out
  out.stateKeys = Object.keys(store.state)
  for (const k of out.stateKeys) {
    const v = store.state[k]
    if (v && typeof v === 'object') {
      const sub = {}
      for (const [kk, vv] of Object.entries(v)) {
        if (Array.isArray(vv)) sub[kk] = `array(${vv.length}) sample=${String(vv[0] || '').slice(0, 80)}`
        else if (typeof vv === 'string') sub[kk] = `string(${vv.length}) ${vv.slice(0, 80)}`
        else if (vv && typeof vv === 'object') sub[kk] = `obj keys=${Object.keys(vv).slice(0, 12).join(',')}`
      }
      out['state_' + k] = sub
    }
  }
  out.actions = Object.keys(store._actions || {}).filter((k) => /read|chapter|content|book/i.test(k)).slice(0, 100)
  out.getters = Object.keys(store.getters || {}).filter((k) => /read|chapter|content|book/i.test(k)).slice(0, 100)
  return out
})
console.log(JSON.stringify(info, null, 2).slice(0, 15000))
process.exit(0)
