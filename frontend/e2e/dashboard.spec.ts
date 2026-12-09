import { expect, test, type Page } from '@playwright/test'
import { join } from 'node:path'

const admin = process.env.E2E_ADMIN_EMAIL!
const employee = process.env.E2E_EMPLOYEE_EMAIL!
const password = process.env.E2E_TEST_PASSWORD!
const screenshots = process.env.E2E_SCREENSHOTS

async function login(page: Page, email: string, value: string) {
  await page.getByLabel('Email address', { exact: true }).fill(email)
  await page.getByLabel('Password', { exact: true }).fill(value)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

async function screenshot(page: Page, name: string) {
  if (screenshots) await page.screenshot({ path: join(screenshots, name), fullPage: true })
}

async function checkSecondaryContrast(page: Page) {
  const ratios = await page.evaluate(() => {
    const luminance = (color: string) => {
      const channels = color.match(/[\d.]+/g)!.slice(0, 3).map(Number).map(value => {
        const channel = value / 255
        return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4
      })
      return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
    }
    return ['.nav-heading', '.metric-top > span:first-child', '.panel-head p', '.chart-legend-label'].map(selector => {
      const element = document.querySelector(selector)!
      const card = element.closest('.sidebar, .metric-card, .panel')!
      const foreground = luminance(getComputedStyle(element).color)
      const background = luminance(getComputedStyle(card).backgroundColor)
      return (Math.max(foreground, background) + 0.05) / (Math.min(foreground, background) + 0.05)
    })
  })
  for (const ratio of ratios) expect(ratio).toBeGreaterThanOrEqual(4.5)
}

test('real admin authentication, dashboard, filters, themes and session expiry', async ({ page, context }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/login')
  await expect(page.getByRole('heading', { name: 'Sign in to your account' })).toBeVisible()
  await screenshot(page, 'frontend-login.png')
  await login(page, admin, 'deliberately-invalid')
  await expect(page.getByText('Invalid email or password.')).toBeVisible()
  await login(page, admin, password)
  await expect(page.getByText('Financial overview')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Truck performance' })).toBeVisible()
  await expect(page.getByRole('img', { name: 'Earned revenue and operating expenses over the selected period' })).toBeVisible()
  await page.getByLabel('Appearance').selectOption('light')
  await checkSecondaryContrast(page)
  const chartPanel = page.getByRole('heading', { name: 'Revenue and expenses' }).locator('..').locator('..').locator('..')
  expect((await chartPanel.boundingBox())!.height).toBeLessThan(430)
  await expect(page.locator('.recharts-area-curve')).toHaveCount(2)
  for (const curve of await page.locator('.recharts-area-curve').all()) {
    expect(await curve.getAttribute('d')).not.toContain('C')
  }
  await screenshot(page, 'frontend-dashboard-light.png')
  await page.reload()
  await expect(page.getByText('Financial overview')).toBeVisible()
  await page.getByLabel('Appearance').selectOption('dark')
  await expect(page.locator('html')).toHaveClass(/dark/)
  await checkSecondaryContrast(page)
  await screenshot(page, 'frontend-dashboard-dark.png')
  await page.getByRole('button', { name: 'Last month' }).click()
  await expect(page.getByRole('heading', { name: 'Financial overview' })).toBeVisible()
  await page.getByRole('button', { name: 'This month' }).click()
  await page.getByLabel('Truck').selectOption({ label: 'DEMO-101' })
  await expect(page.getByRole('cell', { name: 'DEMO-101' })).toBeVisible()
  await page.locator('.user-menu summary').click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in to your account' })).toBeVisible()
  await page.goto('/fleet/synthetic')
  await expect(page).toHaveURL(/\/login$/)
  await login(page, admin, password)
  await expect(page.getByText('Financial overview')).toBeVisible()
  await context.clearCookies()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Sign in to your account' })).toBeVisible()
})

test('employee has operational data only and deep links survive refresh', async ({ page }) => {
  const financialRequests: string[] = []
  page.on('request', request => {
    if (/\/api\/v1\/dashboard\/(trucks|revenue-expenses|receivables)/.test(request.url())) financialRequests.push(request.url())
  })
  await page.goto('/login')
  await login(page, employee, password)
  await expect(page.getByRole('heading', { name: 'Fleet operations' })).toBeVisible()
  await expect(page.getByText('Financial overview')).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Settings' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Rate Calculator' })).toBeVisible()
  expect(financialRequests).toEqual([])
  await page.getByRole('link', { name: 'Rate Calculator' }).click()
  await expect(page.getByRole('heading', { name: 'Rate calculator is coming soon' })).toBeVisible()
  await page.goto('/fleet/synthetic')
  await expect(page.getByText('Truck details are unavailable.')).toBeVisible()
  await page.reload()
  await expect(page.getByText('Truck details are unavailable.')).toBeVisible()
})

test('responsive dashboard and accessible mobile navigation', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/login')
  await login(page, admin, password)
  await expect(page.getByText('Financial overview')).toBeVisible()
  await page.getByLabel('Appearance').selectOption('dark')
  await screenshot(page, 'frontend-dashboard-mobile.png')
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await expect(page.getByRole('dialog', { name: 'Navigation' })).toBeVisible()
  await page.getByRole('button', { name: 'Close navigation' }).click()
  await expect(page.getByRole('dialog', { name: 'Navigation' })).toBeHidden()
  await page.setViewportSize({ width: 900, height: 900 })
  await expect(page.getByText('Financial overview')).toBeVisible()
})

test('cross-tab logout and identity changes synchronize', async ({ page, context }) => {
  await page.goto('/login')
  await login(page, admin, password)
  await expect(page.getByRole('heading', { name: 'Financial overview' })).toBeVisible()
  const other = await context.newPage()
  await other.goto('/dashboard')
  await expect(other.getByRole('heading', { name: 'Financial overview' })).toBeVisible()
  await other.locator('.user-menu summary').click()
  await other.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in to your account' })).toBeVisible()
  await login(other, employee, password)
  await expect(page.getByRole('heading', { name: 'Fleet operations' })).toBeVisible()
  await expect(page.getByText('Financial overview')).toHaveCount(0)
  await other.locator('.user-menu summary').click()
  await other.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in to your account' })).toBeVisible()
})
