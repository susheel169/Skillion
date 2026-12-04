import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { resolve } from 'node:path'

const writes = { Origin: 'http://127.0.0.1:4173', 'X-Skillion-Request': '1' }
const root = '/api/v1/recruitment/simulations'

function testRound(id: string, round: number, action: 'keys' | 'shorten') {
  const backend = resolve('../backend')
  const python = resolve(backend, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
  return execFileSync(python, ['-m', 'tests.recruitment_browser_data', id, String(round), action], {
    cwd: backend,
    env: { ...process.env, SKILLION_DB_NAME: process.env.SKILLION_E2E_DB_NAME },
    encoding: 'utf8',
  })
}

async function openCatalog(page: Page, request: APIRequestContext) {
  const email = `phase4-${randomUUID()}@example.org`
  const password = `Learner test ${randomUUID()}`
  const registered = await request.post('/api/v1/auth/register', {
    headers: writes, data: { full_name: 'Recruitment Learner', email, password },
  })
  expect(registered.status()).toBe(201)
  await page.goto('/#/mock-rounds')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Mock recruitment', exact: true })).toBeVisible()
}

async function begin(page: Page, template: RegExp) {
  await page.getByRole('button', { name: template }).click()
  await expect(page.getByText(/^Simulated cutoff \d+%$/)).toHaveCount(2)
  await page.getByRole('button', { name: 'Create simulation' }).click()
  await expect(page.getByRole('heading', { name: 'Round progression' })).toBeVisible()
  const id = new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('id')
  expect(id).toBeTruthy()
  return id!
}

async function qualify(page: Page, id: string, round: number, from = 0) {
  const keys = JSON.parse(testRound(id, round, 'keys')) as number[]
  for (const [index, choice] of keys.entries()) {
    if (index < from) continue
    const save = await page.request.put(`${root}/${id}/objective/${round}/answers/${index + 1}`, {
      headers: writes, data: { selected_index: choice, marked_for_review: false },
    })
    expect(save.status()).toBe(204)
  }
  await page.reload()
  await page.getByRole('button', { name: 'Submit assessment', exact: true }).click()
  await page.getByRole('button', { name: 'Confirm submission' }).click()
  await expect(page.getByText('Qualified for next round', { exact: true })).toBeVisible()
}

test('desktop candidate progresses through both objective rounds and completes written self-review', async ({ page, request }) => {
  await openCatalog(page, request)
  const id = await begin(page, /Backend Developer/)
  await expect(page.getByRole('button', { name: 'Start round 2' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Start round 1' }).click()
  await expect(page.getByRole('heading', { name: 'Aptitude screening', exact: true })).toBeVisible()
  const keys = JSON.parse(testRound(id, 1, 'keys')) as number[]
  await page.locator('.question-option').nth(keys[0]).click()
  await expect(page.getByText('Saved to your account')).toBeVisible()
  await page.reload()
  await page.getByRole('button', { name: 'Question 1, answered', exact: true }).click()
  await expect(page.getByRole('radio').nth(keys[0])).toBeChecked()
  await qualify(page, id, 1, 1)
  await page.getByRole('button', { name: 'Start round 2' }).click()
  await expect(page.getByRole('heading', { name: 'Technical screening', exact: true })).toBeVisible()
  await qualify(page, id, 2)
  await page.getByRole('button', { name: 'Start round 3' }).click()
  await expect(page.getByRole('heading', { name: 'Interview prompts' })).toBeVisible()
  await expect(page.getByText('Reference guidance', { exact: true })).toHaveCount(0)
  await page.locator('#response-1').fill('I would verify the recorded outcome using a controlled test.')
  await page.getByRole('button', { name: 'Save response 1' }).click()
  await expect(page.getByText(/Response saved/)).toBeVisible()
  await page.reload()
  await expect(page.locator('#response-1')).toHaveValue('I would verify the recorded outcome using a controlled test.')
  await page.getByRole('button', { name: 'Submit written responses' }).click()
  await page.getByRole('button', { name: 'Confirm interview submission' }).click()
  await expect(page.getByRole('heading', { name: 'Guided interview self-review' })).toBeVisible()
  await expect(page.getByText('Reference guidance', { exact: true })).toHaveCount(4)
  await page.locator('#rubric-1-0').selectOption('covered')
  await page.locator('#rubric-1-1').selectOption('partial')
  await page.getByRole('button', { name: 'Finish interview practice' }).click()
  await expect(page.getByRole('heading', { name: 'Recruitment report' })).toBeVisible()
  await expect(page.getByText('Completed', { exact: true })).toBeVisible()
  await expect(page.getByText('Student-reported rubric ratings')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Score and simulated cutoff' })).toBeVisible()
  await page.emulateMedia({ media: 'print' })
  await expect(page.getByRole('button', { name: 'Print report' })).toBeHidden()
  await expect(page.getByRole('heading', { name: 'Simulation outcome' })).toBeVisible()
  await page.emulateMedia({ media: 'screen' })
  await page.getByRole('link', { name: 'Recruitment history', exact: true }).click()
  await page.getByLabel('Status', { exact: true }).selectOption('completed')
  await expect(page.getByRole('link', { name: 'View report' })).toBeVisible()
  await page.getByRole('navigation').getByRole('link', { name: 'Dashboard', exact: true }).click()
  await expect(page.locator('.metric-card').filter({ hasText: 'Simulations completed' }).locator('.metric-value')).toHaveText('1')
  await expect(page.locator('.metric-card').filter({ hasText: 'Assessments completed' }).locator('.metric-value')).toHaveText('0')
})

test('mobile recruitment round expires and links elimination evidence to practice', async ({ page, request }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await openCatalog(page, request)
  const id = await begin(page, /Technical Support Associate/)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await page.getByRole('button', { name: 'Start round 1' }).click()
  await expect(page.getByLabel('Time remaining')).toBeVisible()
  testRound(id, 1, 'shorten')
  await page.reload()
  await expect(page.getByRole('link', { name: 'View final report' })).toBeVisible({ timeout: 15_000 })
  await page.getByRole('link', { name: 'View final report' }).click()
  await expect(page.getByRole('heading', { name: 'Elimination analysis' })).toBeVisible()
  await expect(page.getByText('Time used', { exact: false })).toContainText('submitted at the deadline')
  await expect(page.getByText('Insufficient evidence').first()).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await page.getByRole('link', { name: /^Practise / }).first().click()
  await expect(page.getByRole('heading', { name: 'Configure your assessment' })).toBeVisible()
  await expect(page.getByLabel('Topic', { exact: true })).not.toHaveValue('')
})
