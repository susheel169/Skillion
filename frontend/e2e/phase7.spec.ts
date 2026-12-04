import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { mkdir } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { resolve } from 'node:path'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import type { AxeResults } from 'axe-core'

const backend = resolve('../backend')
const python = process.platform === 'win32' ? resolve(backend, '.venv', 'Scripts', 'python.exe') : resolve(backend, '.venv', 'bin', 'python')
const axeSource = createRequire(import.meta.url).resolve('axe-core/axe.min.js')
const widths = [360, 390, 768, 1024, 1366, 1920]

function fixture(rich = false) {
  const password = `Synthetic ${randomUUID()}`
  const accounts = JSON.parse(execFileSync(python, ['-m', 'tests.phase7_browser_data'], {
    cwd: backend, input: JSON.stringify({ password, rich }), encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'],
  })) as { student: string; faculty: string; officer: string; simulation?: string; assessment?: string }
  return { accounts, password }
}

async function signIn(page: Page, email: string, password: string) {
  await page.goto('/#/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}
async function chooseAppearance(page: Page, mode: 'Dark' | 'Light' | 'System') {
  await page.getByRole('button', { name: 'Appearance', exact: true }).click()
  await page.getByRole('button', { name: mode, exact: true }).click()
}
async function noPageOverflow(page: Page, width: number) {
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
}

async function auditAccessibility(page: Page, label: string) {
  await page.evaluate(() => document.fonts.ready.then(() => undefined))
  await page.addScriptTag({ path: axeSource })
  const result = await page.evaluate(async () => {
    const axe = (window as Window & { axe?: typeof import('axe-core') }).axe
    const report: AxeResults = await axe!.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'] } })
    return report.violations.map(({ id, nodes }) => ({ id, targets: nodes.map(({ target, failureSummary }) => ({ target, failureSummary })) }))
  })
  expect(result, `axe-core violations on ${label}`).toEqual([])
}

test('public landing loads locally and themes persist across reload, navigation, and OS preference changes', async ({ page }) => {
  const origin = 'http://127.0.0.1:4173'
  const fonts: string[] = []
  page.on('request', (request) => { if (request.resourceType() === 'font') fonts.push(request.url()) })
  await page.goto('/')
  const title = page.getByRole('heading', { name: 'Prepare smarter. Go further.' })
  await expect(title).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')

  // Keyboard sequence verifies focus visibility and return from the appearance popover.
  const appearance = page.getByRole('button', { name: 'Appearance', exact: true })
  await appearance.focus()
  await page.keyboard.press('Enter')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Dark', exact: true })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(appearance).toBeFocused()
  await auditAccessibility(page, 'dark landing')
  await chooseAppearance(page, 'Light')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.reload()
  await expect(title).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await auditAccessibility(page, 'light landing')

  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
  await chooseAppearance(page, 'System')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  expect(await page.locator('html').evaluate((root) => parseFloat(getComputedStyle(root).getPropertyValue('--motion')))).toBe(0)
  await page.getByRole('link', { name: 'Create student account' }).click()
  await expect(page.getByRole('heading', { name: 'Create a student account' })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('data-theme-preference', 'system')
  await auditAccessibility(page, 'registration')
  expect(fonts.length).toBeGreaterThan(0)
  expect(fonts.every((font) => font.startsWith(origin))).toBe(true)
})

test('student workspace remains usable at six screen widths with keyboard access and recoverable panel errors', async ({ page }) => {
  const { accounts, password } = fixture()
  await signIn(page, accounts.student, password)
  await expect(page.getByRole('heading', { name: 'Placement Readiness' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Insufficient evidence to calculate readiness' })).toBeVisible()
  expect(await page.getByRole('img', { name: /Role readiness index/ }).count()).toBe(0)
  await auditAccessibility(page, 'empty student dashboard')
  const folder = process.env.SKILLION_VISUAL_DIR
  if (folder) {
    await mkdir(folder, { recursive: true })
    await page.screenshot({ path: resolve(folder, '21-dashboard-empty.jpg'), type: 'jpeg', quality: 87 })
  }
  for (const width of widths) {
    await page.setViewportSize({ width, height: 900 })
    await expect(page.getByRole('heading', { name: 'Placement Readiness' })).toBeVisible()
    await noPageOverflow(page, width)
  }
  await page.setViewportSize({ width: 1366, height: 900 })
  await page.getByRole('button', { name: 'Collapse sidebar' }).click()
  await expect(page.getByRole('button', { name: 'Expand sidebar' })).toBeVisible()
  await page.getByRole('button', { name: 'Expand sidebar' }).click()
  await page.setViewportSize({ width: 390, height: 800 })
  const open = page.getByRole('button', { name: 'Open navigation' })
  await open.focus()
  await page.keyboard.press('Enter')
  const drawer = page.getByRole('dialog', { name: 'Workspace navigation' })
  await expect(drawer.getByRole('link', { name: 'Dashboard', exact: true })).toBeFocused()
  await auditAccessibility(page, 'mobile navigation drawer')
  await page.keyboard.press('Escape')
  await expect(open).toBeFocused()
  await chooseAppearance(page, 'Light')

  let resolveLoading: () => void = () => undefined
  const held = new Promise<void>((resolve) => { resolveLoading = resolve })
  await page.route('**/api/v1/assessments/catalog', async (route) => {
    await held
    await route.fulfill({ status: 503, contentType: 'application/json', body: '{"detail":"Synthetic retry case"}' })
  }, { times: 1 })
  await page.goto('/#/assessments')
  await expect(page.getByRole('status').filter({ hasText: 'Loading assessments' })).toBeVisible()
  resolveLoading()
  await expect(page.getByRole('alert')).toHaveText('Synthetic retry case')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { name: 'Configure your assessment' })).toBeVisible()
  await noPageOverflow(page, 390)
  await auditAccessibility(page, 'light assessment selection')
})

test('rendered visual review covers populated student, recruitment, planner and both staff workspaces', async ({ page }) => {
  test.setTimeout(115_000)
  const { accounts, password } = fixture(true)
  const folder = process.env.SKILLION_VISUAL_DIR
  if (folder) await mkdir(folder, { recursive: true })
  async function capture(name: string, ready: string, fullPage = false) {
    await expect(page.getByRole('heading', { name: ready, exact: true }).first()).toBeVisible()
    await page.evaluate(() => document.fonts.ready.then(() => undefined))
    const width = page.viewportSize()?.width ?? 1366
    await noPageOverflow(page, width)
    if (folder) await page.screenshot({ path: resolve(folder, `${name}.jpg`), type: 'jpeg', quality: 87, fullPage, animations: 'disabled' })
  }
  await page.setViewportSize({ width: 1366, height: 960 })
  await page.goto('/')
  await capture('01-landing-dark', 'Prepare smarter. Go further.', true)
  await page.goto('/#/login')
  await capture('02-login', 'Sign in to Skillion')
  await auditAccessibility(page, 'sign-in')
  await page.goto('/#/register')
  await capture('03-registration', 'Create a student account')
  await signIn(page, accounts.student, password)
  await expect(page.getByRole('img', { name: /Role readiness index/ })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Readiness history' })).toBeVisible()
  await page.locator('.intelligence-chart svg.recharts-surface[role="application"]').waitFor()
  await capture('04-dashboard-dark', 'Placement Readiness')
  await chooseAppearance(page, 'Light')
  await capture('05-dashboard-light', 'Placement Readiness')
  await page.goto('/#/assessments')
  await capture('06-assessment-selection', 'Configure your assessment')
  await page.getByRole('button', { name: 'Timed', exact: true }).click()
  await page.getByRole('button', { name: 'Start assessment', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Question palette' })).toBeVisible()
  await capture('07-assessment-timed', 'Question palette')
  await auditAccessibility(page, 'timed question')
  await page.setViewportSize({ width: 390, height: 844 })
  await capture('22-mobile-timed', 'Question palette', true)
  await page.setViewportSize({ width: 1366, height: 960 })
  await page.locator('label.question-option').first().click()
  await expect(page.getByText('Saved to your account')).toBeVisible()
  await page.getByRole('button', { name: 'Submit assessment' }).click()
  await expect(page.getByRole('dialog', { name: 'Submit this assessment?' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Submit assessment' })).toBeFocused()
  await page.getByRole('button', { name: 'Submit assessment' }).click()
  await page.getByRole('button', { name: 'Confirm submission' }).click()
  await expect(page.getByRole('heading', { name: 'Answer review' })).toBeVisible()
  await page.goto(`/#/assessment-result?id=${accounts.assessment}`)
  await page.locator('.topic-chart svg.recharts-surface[role="application"]').waitFor()
  await capture('08-assessment-results', 'Assessment results')
  await page.locator('.review-item summary').first().click()
  await page.getByRole('region', { name: 'Answer review' }).scrollIntoViewIfNeeded()
  if (folder) await page.screenshot({ path: resolve(folder, '23-assessment-explanation.jpg'), type: 'jpeg', quality: 87 })

  await chooseAppearance(page, 'Dark')
  await page.goto('/#/mock-rounds')
  await expect(page.getByRole('button', { name: /Backend Developer/ }).first()).toBeVisible()
  await capture('09-recruitment-catalog', 'Mock recruitment')
  await page.goto(`/#/mock-rounds?view=report&id=${accounts.simulation}`)
  await expect(page.getByRole('button', { name: 'Print report' })).toBeVisible()
  const reportHeading = (await page.locator('#page-heading').textContent()) ?? ''
  await capture('10-recruitment-report', reportHeading)
  await page.locator('.round-report-chart svg.recharts-surface[role="application"]').first().scrollIntoViewIfNeeded()
  if (folder) await page.screenshot({ path: resolve(folder, '24-recruitment-charts.jpg'), type: 'jpeg', quality: 87 })
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('.sidebar')).toBeHidden()
  expect(await page.locator('.recruitment-report .panel').first().evaluate((panel) => getComputedStyle(panel).backgroundColor)).toBe('rgb(255, 255, 255)')
  if (folder) await page.screenshot({ path: resolve(folder, '11-recruitment-print.jpg'), type: 'jpeg', quality: 87 })
  await page.emulateMedia({ media: 'screen' })
  await page.goto('/#/skill-gaps')
  await capture('12-skill-gaps', 'Competency comparison')
  await page.goto('/#/career-alignment')
  await capture('13-career-alignment', 'Compare two roles')
  await page.goto('/#/learning-plan')
  await capture('14-learning-planner', 'Your study schedule')
  await page.locator('.intelligence-task').first().scrollIntoViewIfNeeded()
  if (folder) await page.screenshot({ path: resolve(folder, '25-planner-task.jpg'), type: 'jpeg', quality: 87 })
  await page.goto('/#/assigned-training')
  await capture('15-assigned-training', 'Synthetic SQL review workshop')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/#/dashboard')
  await expect(page.getByRole('img', { name: /Role readiness index/ })).toBeVisible()
  await capture('16-mobile-dashboard', 'Placement Readiness', true)
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await expect(page.getByRole('dialog', { name: 'Workspace navigation' })).toBeVisible()
  if (folder) await page.screenshot({ path: resolve(folder, '17-mobile-navigation.jpg'), type: 'jpeg', quality: 87 })
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Sign out' }).click()

  await page.setViewportSize({ width: 1366, height: 960 })
  await signIn(page, accounts.faculty, password)
  await page.getByRole('button', { name: 'Publish cohort report' }).click()
  await expect(page.getByRole('region', { name: 'Published metric data' }).getByText('Verified enrollment', { exact: true })).toBeVisible()
  await page.locator('.institution-chart svg.recharts-surface[role="application"]').waitFor()
  await capture('18-faculty-overview', 'Faculty Overview')
  await auditAccessibility(page, 'faculty overview')
  await page.getByRole('button', { name: 'Sign out' }).click()
  await signIn(page, accounts.officer, password)
  await expect(page.getByRole('region', { name: 'Published metric data' })).toBeVisible()
  await chooseAppearance(page, 'Light')
  await capture('19-placement-overview-light', 'Placement Overview')
  await auditAccessibility(page, 'placement overview in light mode')
  await page.setViewportSize({ width: 360, height: 810 })
  await capture('20-mobile-staff', 'Placement Overview')
})
