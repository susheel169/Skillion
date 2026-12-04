import { expect, test } from '@playwright/test'
import type { APIRequestContext, Page } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { resolve } from 'node:path'

async function openAssessmentBuilder(page: Page, request: APIRequestContext) {
  const email = `phase3-${randomUUID()}@example.org`
  const password = `Test learner ${randomUUID()}`
  const response = await request.post('/api/v1/auth/register', {
    headers: { Origin: 'http://127.0.0.1:4173', 'X-Skillion-Request': '1' },
    data: { full_name: 'Assessment Learner', email, password },
  })
  expect(response.status()).toBe(201)
  await page.goto('/#/assessments')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Configure your assessment' })).toBeVisible()
}

test('student configures, resumes, submits, reviews, searches history, and retakes', async ({ page, request }) => {
  await openAssessmentBuilder(page, request)
  await page.getByRole('button', { name: 'Technical', exact: true }).click()
  await page.getByLabel('Topic', { exact: true }).selectOption('python')
  await page.getByLabel('Difficulty', { exact: true }).selectOption('easy')
  await expect(page.getByText('10 eligible questions', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '20 questions' })).toBeDisabled()
  await page.getByRole('button', { name: 'Start assessment' }).click()
  await expect(page).toHaveURL(/#\/assessment-attempt\?id=/)
  await expect(page.getByRole('heading', { name: 'Question palette' })).toBeVisible()
  await expect(page.locator('.question-option')).toHaveCount(4)
  await expect(page.getByText('Correct answer', { exact: true })).toHaveCount(0)

  const firstAttempt = page.url()
  const firstPrompt = await page.locator('#question-heading').innerText()
  await page.locator('.question-option').first().click()
  await expect(page.getByText('Saved to your account')).toBeVisible()
  await page.getByRole('button', { name: 'Mark for review' }).click()
  await expect(page.getByRole('button', { name: 'Marked for review', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await expect(page.getByText('Question 2 of 10', { exact: true })).toBeVisible()
  await page.locator('.question-option').nth(1).click()
  await expect(page.getByRole('button', { name: 'Question 2, answered', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Clear answer' }).click()
  await expect(page.getByRole('button', { name: 'Question 2, unanswered', exact: true })).toBeVisible()

  await page.reload()
  await expect(page).toHaveURL(firstAttempt)
  await page.getByRole('button', { name: 'Question 1, answered, marked for review', exact: true }).click()
  await expect(page.locator('#question-heading')).toHaveText(firstPrompt)
  await expect(page.getByRole('radio').first()).toBeChecked()
  await page.getByRole('button', { name: 'Submit assessment' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('button', { name: 'Keep working' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await page.getByRole('button', { name: 'Submit assessment' }).click()
  await page.getByRole('button', { name: 'Confirm submission' }).click()
  await expect(page).toHaveURL(/#\/assessment-result\?id=/)
  await expect(page.getByRole('heading', { name: 'Topic performance' })).toBeVisible()
  await expect(page.locator('.result-metrics > div').filter({ hasText: 'Unanswered' }).locator('dd')).toHaveText('9')
  await page.locator('.review-item summary').first().click()
  await expect(page.getByText('Correct answer', { exact: true }).first()).toBeVisible()
  await expect(page.getByText('Explanation', { exact: true }).first()).toBeVisible()

  await page.getByRole('link', { name: 'Dashboard', exact: true }).click()
  await expect(page.locator('.metric-card').filter({ hasText: 'Assessments completed' }).locator('.metric-value')).toHaveText('1')
  await expect(page.locator('.metric-card').filter({ hasText: 'Skills evaluated' }).locator('.metric-value')).toHaveText('1')
  await expect(page.getByRole('heading', { name: 'Recent assessment activity' })).toBeVisible()
  await page.getByRole('navigation').getByRole('link', { name: 'Assessment History' }).click()
  await page.getByRole('searchbox', { name: 'Search' }).fill('absent search term')
  await page.getByRole('button', { name: 'Search history' }).click()
  await expect(page.getByText('No completed assessments match this view.')).toBeVisible()
  await page.getByRole('searchbox', { name: 'Search' }).fill('python')
  await page.getByRole('button', { name: 'Search history' }).click()
  await page.getByRole('link', { name: 'View results' }).click()
  await page.getByRole('button', { name: 'Retake assessment' }).click()
  await expect(page).toHaveURL(/#\/assessment-attempt\?id=/)
  await expect(page).not.toHaveURL(firstAttempt)
  await expect(page.getByText('0 answered · 10 unanswered')).toBeVisible()
})

test('timed assessment fits a phone and submits automatically against the database deadline', async ({ page, request }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await openAssessmentBuilder(page, request)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await page.getByRole('button', { name: 'Timed', exact: true }).click()
  await page.getByRole('button', { name: 'Start assessment' }).click()
  await expect(page.getByLabel('Time remaining')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  const id = new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('id')
  expect(id).toBeTruthy()

  const backend = resolve('../backend')
  const python = resolve(backend, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python')
  execFileSync(python, ['-m', 'tests.shorten_browser_timer', id!], {
    cwd: backend, env: { ...process.env, SKILLION_DB_NAME: process.env.SKILLION_E2E_DB_NAME },
  })

  await page.reload()
  await expect(page.getByRole('heading', { name: 'Assessment results', exact: true })).toBeVisible({ timeout: 12_000 })
  await expect(page.getByText(/Automatically submitted at the time limit/)).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
})
