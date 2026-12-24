import { chromium } from 'playwright-core';
import fs from 'node:fs';
import path from 'node:path';
const out = path.resolve('docs');
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
const shots = [
  ['dashboard', '/#/projects'],
  ['script', '/#/project/p-changye/script'],
  ['storyboard', '/#/project/p-changye/storyboard'],
  ['characters', '/#/project/p-changye/characters'],
  ['templates', '/#/templates'],
];
for (const [name, route] of shots) {
  await page.goto('http://127.0.0.1:4173' + route, { waitUntil: 'networkidle' });
  await page.waitForTimeout(600);
  await page.screenshot({ path: path.join(out, `${name}.png`), fullPage: false });
}
const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
await mobile.goto('http://127.0.0.1:4173/#/projects', { waitUntil: 'networkidle' });
await mobile.waitForTimeout(500);
await mobile.screenshot({ path: path.join(out, 'mobile.png'), fullPage: false });
await browser.close();
console.log('done');
