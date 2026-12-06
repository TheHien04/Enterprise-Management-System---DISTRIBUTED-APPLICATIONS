import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

async function expectNoA11yViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  expect(results.violations).toEqual([])
}

async function signInAs(page: Page, username: string) {
  await page.goto('/login')
  await page.getByRole('button', { name: new RegExp(username, 'i') }).click()
  await expect(page).toHaveURL(username === 'customer01' ? /\/shipments(?:\?|$)/ : /\/dashboard(?:\?|$)/)
}

test('public landing works at mobile width and supports keyboard navigation', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toContainText('One clear view.')

  await page.keyboard.press('Tab')
  await expect(page.locator(':focus')).toHaveAccessibleName('Logistics ABC home')
  const overflowsHorizontally = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  )
  expect(overflowsHorizontally).toBe(false)
  await expectNoA11yViolations(page)
})

test('login page exposes labeled fields and an accessible validation error', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/login')
  await expect(page.getByLabel('Username')).toBeVisible()
  await expect(page.getByLabel('Password')).toBeVisible()
  const overflowsHorizontally = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  )
  expect(overflowsHorizontally).toBe(false)
  await expectNoA11yViolations(page)
  await page.route('**/api/v1/auth/login', (route) => route.fulfill({
    status: 401,
    contentType: 'application/json',
    body: JSON.stringify({ detail: 'Invalid username or password' }),
  }))
  await page.getByLabel('Username').fill('sale01')
  await page.getByLabel('Password').fill('incorrect-password')
  await page.getByRole('button', { name: 'Sign in to platform' }).click()
  await expect(page.getByRole('alert')).toBeVisible()
})

test('Operations user can open shipment operations', async ({ page }) => {
  await signInAs(page, 'ops01')
  await page.getByRole('link', { name: 'Shipment visibility', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Shipment visibility' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add shipment' })).toBeVisible()
})

test('Customer user sees only the account-scoped shipment portal', async ({ page }) => {
  await signInAs(page, 'customer01')
  await expect(page.getByRole('heading', { name: 'Track the shipments linked to your account' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add shipment' })).toHaveCount(0)
  await expectNoA11yViolations(page)
})

test('Administrator can reach administration after login', async ({ page }) => {
  await signInAs(page, 'admin01')
  await page.getByRole('link', { name: 'Admin', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Administration' })).toBeVisible()
})
