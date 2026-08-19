import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const output = new URL('../../.runtime/e2e/', import.meta.url)
const screenshotPath = name => fileURLToPath(new URL(name, output))
await mkdir(output, { recursive: true })
const browser = await chromium.launch({ executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
const errors = []
page.on('console', message => { if (message.type() === 'error') errors.push(message.text()) })
page.on('pageerror', error => errors.push(error.message))

await page.goto('http://127.0.0.1:5173/login', { waitUntil: 'networkidle' })
await page.screenshot({ path: screenshotPath('login.png'), fullPage: true })
await page.getByLabel('用户名').fill('linxiaoyu')
await page.getByLabel('密码').fill('demo123')
await page.getByRole('button', { name: '登录', exact: true }).click()
await page.waitForURL('**/rm/dashboard')
await page.getByText('优先经营机会').waitFor()
await page.screenshot({ path: screenshotPath('rm-dashboard.png'), fullPage: true })

const sidebarBefore = await page.locator('.sidebar').boundingBox()
await page.locator('.main-column').evaluate(element => { element.scrollTop = 600 })
const sidebarAfter = await page.locator('.sidebar').boundingBox()
if (!sidebarBefore || !sidebarAfter || sidebarBefore.y !== sidebarAfter.y || sidebarAfter.y !== 0) {
  throw new Error('左侧导航未保持固定')
}
await page.getByRole('navigation').getByRole('link', { name: '新增企业' }).click()
await page.getByLabel('企业名称').waitFor()
if (await page.locator('label').filter({ hasText: /^生命周期/ }).count()) throw new Error('新增企业表单不应输入生命周期')
await page.screenshot({ path: screenshotPath('enterprise-create.png'), fullPage: true })

await page.getByRole('button', { name: '退出登录' }).click()
await page.getByLabel('用户名').fill('admin')
await page.getByLabel('密码').fill('admin123')
await page.getByRole('button', { name: '登录', exact: true }).click()
await page.waitForURL('**/admin/overview')
await page.getByRole('link', { name: '数据集' }).click()
await page.getByText('上传企业月度快照 CSV').waitFor()
if (await page.locator('input[type=file]').count() !== 1) throw new Error('数据集页面缺少文件输入')
await page.screenshot({ path: screenshotPath('admin-datasets.png'), fullPage: true })

await page.setViewportSize({ width: 390, height: 844 })
await page.goto('http://127.0.0.1:5173/admin/overview', { waitUntil: 'networkidle' })
if (await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1)) {
  throw new Error('移动端页面出现全局横向溢出')
}
await page.screenshot({ path: screenshotPath('admin-mobile.png'), fullPage: true })
await browser.close()
if (errors.length) throw new Error(`浏览器控制台错误：${errors.join(' | ')}`)
console.log('E2E 页面检查通过：登录、角色路由、固定导航、企业表单、数据上传及移动端布局。')
