import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'
import { randomUUID } from 'node:crypto'

function student() {
  return {
    full_name: 'Student Example',
    email: `test-${randomUUID()}@example.org`,
    password: `Testing ${randomUUID()}`,
  }
}

async function register(page: Page, account: ReturnType<typeof student>) {
  await page.getByLabel('Full name').fill(account.full_name)
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByLabel('Confirm password', { exact: true }).fill(account.password)
  await page.getByRole('button', { name: 'Create account' }).click()
}

async function signIn(page: Page, email: string, password: string) {
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

test('student registers, signs in, edits the profile, refreshes, and signs out', async ({ page, context }) => {
  const account = student()
  await page.goto('/#/profile')
  await expect(page.getByRole('heading', { name: 'Sign in to Skillion' })).toBeVisible()
  await expect(page).toHaveURL(/#\/login$/)
  await page.getByRole('link', { name: 'Create a student account' }).click()
  await expect(page.getByRole('heading', { name: 'Create a student account' })).toBeVisible()
  await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute('type', 'password')
  await page.getByRole('button', { name: 'Show password', exact: true }).click()
  await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute('type', 'text')
  await page.getByRole('button', { name: 'Hide password', exact: true }).click()
  await register(page, account)
  await expect(page.getByRole('status')).toHaveText('Account created. Sign in to continue.')
  await expect(page.getByLabel('Email address')).toHaveValue(account.email)

  await signIn(page, account.email, account.password)
  await expect(page).toHaveURL(/#\/profile$/)
  await expect(page.getByLabel('Full name')).toHaveValue(account.full_name)
  expect((await context.cookies()).find((cookie) => cookie.name === 'skillion_session')).toMatchObject({
    httpOnly: true,
    sameSite: 'Strict',
  })
  expect(await page.evaluate(() => localStorage.length)).toBe(0)

  const newEmail = account.email.replace('@', '-updated@')
  const fields = [
    ['Full name', 'Updated Student'],
    ['Email address', newEmail],
    ['Current password', account.password],
    ['Roll number', '23-CSE/101'],
    ['College', 'Example Institute of Technology'],
    ['Department', 'Computer Science and Engineering'],
    ['Graduation year', '2027'],
    ['CGPA (out of 10)', '7.30'],
    ['Preferred programming languages', 'Java\nPython'],
    ['Technical skills (self-reported)', 'SQL, including joins\nReact'],
    ['Target job roles', 'Backend Developer\nQA Engineer'],
  ] as const
  for (const [label, value] of fields) await page.getByLabel(label, { exact: true }).fill(value)
  await expect(page.getByRole('heading', { name: 'Assessment-verified skills' })).toBeVisible()
  await page.getByRole('button', { name: 'Save profile' }).click()
  await expect(page.getByRole('status')).toHaveText('Profile saved.')
  await page.reload()
  for (const [label, value] of fields) {
    if (label !== 'Current password') await expect(page.getByLabel(label, { exact: true })).toHaveValue(value)
  }

  await page.getByRole('link', { name: 'Dashboard', exact: true }).click()
  await expect(page.getByText('Welcome, Updated Student.', { exact: false })).toBeVisible()
  await expect(page.locator('.metric-card').filter({ hasText: 'Simulations completed' }).locator('.metric-value')).toHaveText('0')
  await expect(page.getByText('Unavailable', { exact: true })).toHaveCount(1)
  await page.getByLabel('Assessment performance time range').selectOption('12')
  await expect(page.getByText('No assessment scores in the last 12 weeks.')).toBeVisible()
  await page.getByRole('button', { name: 'How readiness works' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toBeHidden()

  await page.goto('/#/faculty-analytics')
  await expect(page.getByRole('heading', { name: 'Access restricted' })).toBeVisible()
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Faculty Analytics' })).toBeHidden()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in to Skillion' })).toBeVisible()
  await page.goto('/#/dashboard')
  await expect(page).toHaveURL(/#\/login$/)
  expect((await context.cookies()).find((cookie) => cookie.name === 'skillion_session')).toBeUndefined()
})

test('authentication forms display password mismatch, duplicate email, and invalid credentials', async ({ page }) => {
  const account = student()
  await page.goto('/#/register')
  await page.getByLabel('Full name').fill(account.full_name)
  await page.getByLabel('Email address').fill(account.email)
  await page.getByLabel('Password', { exact: true }).fill(account.password)
  await page.getByLabel('Confirm password', { exact: true }).fill('Different password')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByText('The two passwords must match.')).toBeVisible()
  await register(page, account)

  await signIn(page, account.email, 'Totally different secret')
  await expect(page.getByRole('alert')).toHaveText('Email or password is incorrect.')
  await page.getByRole('link', { name: 'Create a student account' }).click()
  await register(page, { ...account, email: account.email.toUpperCase() })
  await expect(page.getByRole('alert')).toHaveText('An account already uses this email address.')
})

test('mobile forms and Phase 1 navigation work at 320px', async ({ page, request }) => {
  const account = student()
  const registered = await request.post('/api/v1/auth/register', {
    headers: { Origin: 'http://127.0.0.1:4173', 'X-Skillion-Request': '1' },
    data: account,
  })
  expect(registered.status()).toBe(201)
  await page.setViewportSize({ width: 320, height: 800 })
  await page.goto('/#/login')
  await expect(page.getByRole('heading', { name: 'Sign in to Skillion' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await signIn(page, account.email, account.password)
  await expect(page.getByRole('heading', { name: 'Placement Readiness' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)

  const menu = page.getByRole('button', { name: 'Open navigation' })
  await menu.click()
  await expect(page.getByRole('link', { name: 'Dashboard' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(menu).toBeFocused()
  await menu.click()
  await page.getByRole('link', { name: 'Mock Rounds' }).click()
  await expect(page.getByRole('heading', { name: 'Mock recruitment', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: /Backend Developer/ })).toBeVisible()
  await expect(menu).toHaveAttribute('aria-expanded', 'false')

  await page.getByRole('link', { name: 'Student Profile' }).click()
  await expect(page.getByLabel('Full name')).toHaveValue(account.full_name)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
})
