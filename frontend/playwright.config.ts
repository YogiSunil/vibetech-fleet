import { defineConfig } from '@playwright/test'

if (!process.env.E2E_BASE_URL || !process.env.E2E_ADMIN_EMAIL || !process.env.E2E_EMPLOYEE_EMAIL || !process.env.E2E_TEST_PASSWORD) {
  throw new Error('Set E2E_BASE_URL, E2E_ADMIN_EMAIL, E2E_EMPLOYEE_EMAIL and E2E_TEST_PASSWORD for the isolated browser test environment.')
}

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL,
    headless: true,
    launchOptions: { executablePath: process.env.CHROME_PATH },
  },
})
