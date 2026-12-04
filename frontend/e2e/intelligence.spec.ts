import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { resolve } from 'node:path'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

const backend = resolve('../backend')
const python = process.platform === 'win32' ? resolve(backend, '.venv', 'Scripts', 'python.exe') : resolve(backend, '.venv', 'bin', 'python')
const noReadiness = 'Insufficient evidence to calculate readiness'

async function signIn(page: Page, evidence: 'none' | 'limited' | 'sufficient', path = '/#/dashboard') {
  const fixture = { evidence, full_name: 'Readiness Test Learner', email: `intelligence-${randomUUID()}@example.org`, password: `Testing ${randomUUID()}` }
  execFileSync(python, ['-m', 'tests.intelligence_browser_data'], {
    cwd: backend, input: JSON.stringify(fixture), stdio: ['pipe', 'pipe', 'pipe'],
  })
  await page.goto(path)
  await expect(page.getByRole('heading', { name: 'Sign in to Skillion' })).toBeVisible()
  await page.getByLabel('Email address').fill(fixture.email)
  await page.getByLabel('Password', { exact: true }).fill(fixture.password)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

test('empty evidence, keyboard-accessible explanation, role comparison, and adaptive practice', async ({ page }) => {
  await signIn(page, 'none')
  await expect(page.getByRole('heading', { name: noReadiness })).toBeVisible()
  await expect(page.getByRole('progressbar', { name: 'Weighted evidence coverage' })).toHaveAttribute('value', '0')
  const explain = page.getByRole('button', { name: 'How readiness works' })
  await explain.focus()
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('table')).toBeVisible()
  await expect(dialog.getByText('Algorithm 1.0.0', { exact: false })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(explain).toBeFocused()

  await page.getByRole('link', { name: 'Career Alignment' }).click()
  const group = page.getByRole('region', { name: 'More evidence needed' })
  await expect(group.getByText(noReadiness, { exact: true })).toHaveCount(6)
  await page.getByLabel('First role').selectOption('backend')
  await page.getByLabel('Second role').selectOption('technical-support')
  const firstRole = page.locator('.intelligence-compare-slot').first()
  await expect(firstRole.getByRole('heading', { name: 'Backend Developer' })).toBeVisible()
  await firstRole.getByRole('button', { name: 'Set as primary target' }).click()
  await expect(firstRole.getByText('Primary target', { exact: true })).toBeVisible()
  await firstRole.getByRole('link', { name: 'View role evidence and recommendations' }).click()
  await page.getByLabel('Filter topics').selectOption('critical')
  await expect(page.getByRole('heading', { name: 'Competency comparison' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Not measurable by the current platform' })).toBeVisible()
  const recommendations = page.locator('.intelligence-recommendations')
  await recommendations.getByRole('button', { name: 'Start adaptive practice' }).first().click()
  await expect(page).toHaveURL(/#\/assessment-attempt\?id=/)
  await expect(page.getByText('Repeated question · Revision practice')).toHaveCount(0)
})

test('limited evidence, learning task completion and refresh at 360px', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 790 })
  await signIn(page, 'limited', '/#/skill-gaps?role=backend&topic=sql')
  await expect(page.getByRole('heading', { name: noReadiness })).toBeVisible()
  const evidence = page.locator('.intelligence-topic').filter({ has: page.getByRole('heading', { name: 'SQL', exact: true }) })
  await expect(evidence.getByText('5 distinct questions · 3 correct · 2 incorrect · 0 unanswered')).toBeVisible()
  await expect(evidence.getByText('Limited evidence', { exact: false }).first()).toBeVisible()
  await expect(evidence.getByText('60% current')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)

  await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.getByRole('link', { name: 'Learning Plan', exact: true }).click()
  await page.getByLabel('Sat', { exact: true }).check()
  await page.getByLabel('Sun', { exact: true }).check()
  await page.getByRole('button', { name: 'Generate plan', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Your study schedule' })).toBeVisible()
  await page.getByRole('button', { name: 'Mark study complete' }).first().click()
  await expect(page.getByText('Self-reported complete', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Start task assessment' }).first().click()
  await expect(page).toHaveURL(/#\/assessment-attempt\?id=/)
  await page.reload()
  await page.getByRole('button', { name: 'Submit assessment' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm submission' }).click()
  await expect(page.getByRole('heading', { name: 'Assessment results', exact: true })).toBeVisible()
  await page.goto('/#/learning-plan')
  await expect(page.getByText('Assessment verified', { exact: true })).toBeVisible()
  await expect(page.getByText('Self-reported complete', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  await page.goto('/#/dashboard')
  await expect(page.getByText('1 assessment-verified · 1 self-reported', { exact: false })).toBeVisible()
})

test('sufficient evidence displays the real index, versioned trend, and role-specific results', async ({ page }) => {
  await signIn(page, 'sufficient')
  const card = page.locator('.metric-card').filter({ hasText: 'Readiness index' })
  await expect(card.locator('.metric-value')).toHaveText('100')
  await expect(card.getByText('100% evidence coverage')).toBeVisible()
  await page.getByLabel('Readiness history time range').selectOption('8')
  await page.getByText('Readiness history data', { exact: false }).click()
  const table = page.getByRole('region', { name: 'Readiness history data table' }).getByRole('table')
  await expect(table.getByRole('cell', { name: '100%', exact: true }).first()).toBeVisible()
  await page.getByRole('link', { name: 'Career Alignment' }).click()
  const region = page.getByRole('region', { name: 'Sufficient evidence', exact: true })
  await expect(region.getByRole('heading', { name: 'Backend Developer' })).toBeVisible()
  const backendCard = region.locator('.intelligence-alignment').filter({
    has: page.getByRole('heading', { name: 'Backend Developer', exact: true }),
  })
  await expect(backendCard.getByText('100 / 100', { exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'More evidence needed' }).getByText(noReadiness).first()).toBeVisible()
})
