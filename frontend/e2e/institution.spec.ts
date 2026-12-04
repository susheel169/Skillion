import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { resolve } from 'node:path'
import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

const backend = resolve('../backend')
const python = process.platform === 'win32' ? resolve(backend, '.venv', 'Scripts', 'python.exe') : resolve(backend, '.venv', 'bin', 'python')

function provision(large = false) {
  const password = `Testing ${randomUUID()}`
  const accounts = JSON.parse(execFileSync(python, ['-m', 'tests.institution_browser_data'], {
    cwd: backend, input: JSON.stringify({ password, large }), encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'],
  })) as Record<'faculty' | 'placement_officer' | 'student', string>
  return { accounts, password }
}

async function login(page: Page, email: string, password: string) {
  await page.goto('/#/login')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

test('faculty searches authorized learners and publishes a training activity which students can complete', async ({ page }) => {
  const { accounts, password } = provision()
  await login(page, accounts.faculty, password)
  await expect(page.getByRole('heading', { name: 'Faculty Overview' })).toBeVisible()
  await expect(page.getByRole('status').filter({ hasText: 'Cohort results are withheld' })).toBeVisible()
  await expect(page.getByLabel('Department and graduation batch').locator('option')).toHaveCount(1)
  await page.getByRole('link', { name: 'Student Preparation' }).click()
  await page.getByLabel('Name or roll number').fill('TEST-101')
  await page.getByRole('button', { name: 'Search students' }).click()
  const open = page.getByRole('button', { name: 'Open summary for Browser student' })
  await open.focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Browser student · Preparation summary' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Print student summary' })).toBeVisible()
  await page.getByRole('link', { name: 'Training Initiatives' }).click()
  await page.getByLabel('Title', { exact: true }).fill('SQL refresher')
  await page.getByLabel('Description and learning objective').fill('Work through joins and explain each operation.')
  await page.getByRole('combobox', { name: 'Topic', exact: true }).selectOption('sql')
  await page.getByRole('combobox', { name: 'Activity type', exact: true }).selectOption('workshop')
  await page.getByRole('button', { name: 'Save draft' }).click()
  await expect(page.getByRole('heading', { name: 'SQL refresher' })).toBeVisible()
  await page.getByRole('button', { name: 'Publish and assign cohort' }).click()
  await expect(page.getByText('Status updated.')).toBeVisible()
  await page.getByRole('button', { name: 'Training report', exact: true }).click()
  await expect(page.getByText('Insufficient comparable evidence', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await login(page, accounts.student, password)
  await expect(page.getByRole('heading', { name: 'Placement Readiness' })).toBeVisible()
  await page.getByRole('link', { name: 'Assigned Training' }).click()
  await expect(page.getByText('Staff with individual summary permission: Browser faculty', { exact: false })).toBeVisible()
  await page.getByRole('button', { name: 'Report participation' }).click()
  await expect(page.getByText('Self-reported participation', { exact: true })).toBeVisible()
  await page.reload()
  await expect(page.getByText('Self-reported participation', { exact: true })).toBeVisible()
})

test('placement officer sees an empty cohort, publishes a protected report, and downloads CSV on mobile', async ({ page }) => {
  const { accounts, password } = provision(true)
  await page.setViewportSize({ width: 360, height: 820 })
  await login(page, accounts.placement_officer, password)
  await expect(page.getByRole('heading', { name: 'Placement Overview' })).toBeVisible()
  await page.getByLabel('Department and graduation batch').selectOption({ label: 'Electronics · Class of 2027' })
  await expect(page.getByRole('status').filter({ hasText: 'no verified student enrollments' })).toBeVisible()
  await page.getByLabel('Department and graduation batch').selectOption({ label: 'Computing · Class of 2027' })
  await page.getByRole('button', { name: 'Publish cohort report' }).click()
  await expect(page.getByRole('region', { name: 'Published metric data' }).getByText('Verified enrollment', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(360)
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.getByRole('link', { name: 'Skill Gap Analytics' }).click()
  await expect(page.getByRole('region', { name: 'Published metric data' }).getByText('Needs diagnostics').first()).toBeVisible()
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.getByRole('link', { name: 'Reports' }).click()
  await expect(page.getByRole('button', { name: 'Print report' })).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Download CSV' }).click()
  const downloaded = await download
  expect(downloaded.suggestedFilename()).toBe('skillion-preparation.csv')
  const csv = await readFile(await downloaded.path(), 'utf8')
  expect(csv).toContain('Verified enrollment')
  expect(csv).not.toContain('TEST-101')
})
