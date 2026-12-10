import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { expect, test, type Download, type Page } from '@playwright/test'
import { getDocument } from 'pdfjs-dist/legacy/build/pdf.mjs'

async function shot(page: Page, name: string) {
  if (process.env.E2E_SCREENSHOTS) await page.screenshot({ path: join(process.env.E2E_SCREENSHOTS, name), fullPage: true })
}

async function expectWorkflowInvoicePdf(bytes: Uint8Array) {
  const loadingTask = getDocument({ data: new Uint8Array(bytes) })
  const document = await loadingTask.promise
  expect(document.numPages).toBeGreaterThan(0)
  const text: string[] = []
  for (let number = 1; number <= document.numPages; number++) {
    const content = await (await document.getPage(number)).getTextContent()
    text.push(...content.items.flatMap(item => 'str' in item ? [item.str] : []))
  }
  await loadingTask.destroy()
  expect(text.join(' ')).toContain('FLOW-INV-1')
  expect(text.join(' ')).toContain('Fictional Workflow Fleet')
  expect(text.join(' ')).not.toContain('Fictional Workflow Fleet Updated')
}

async function login(page: Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email address', { exact: true }).fill(email)
  await page.getByLabel('Password', { exact: true }).fill(process.env.E2E_TEST_PASSWORD!)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/dashboard/)
}

async function chooseTruck(page: Page, label: string) {
  const field = page.getByRole('combobox', { name: label, exact: true })
  const value = await field.locator('option').filter({ hasText: 'FLOW-101' }).getAttribute('value')
  if (!value) throw new Error('Workflow truck not found')
  await field.selectOption(value)
}

async function expense(page: Page, name: string, amount: string, classification: string, assignment: 'truck' | 'load' | 'both' | 'company') {
  await page.getByRole('button', { name: 'Add expense' }).click()
  await page.getByLabel('Financial classification').selectOption(classification)
  await page.getByLabel('Amount *').fill(amount)
  await page.getByLabel('Vendor', { exact: true }).fill(name)
  if (assignment === 'load' || assignment === 'both') await page.getByLabel('Associated load').selectOption({ label: 'FLOW-LOAD-1' })
  if (assignment === 'truck' || assignment === 'both') await chooseTruck(page, 'Associated truck')
  await page.getByRole('button', { name: 'Save expense' }).click()
  await expect(page.getByText('Expense recorded.')).toBeVisible()
}

test('complete fictional workflow reconciles dashboard and persists', async ({ page }) => {
  test.setTimeout(180000)
  page.setDefaultTimeout(10000)
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/login')
  await shot(page, '01-login.png')
  await login(page, process.env.E2E_ADMIN_EMAIL!)
  await page.goto('/settings')
  await page.getByLabel('Company name').fill('Fictional Workflow Fleet')
  await page.getByRole('button', { name: 'Save company' }).click()
  await expect(page.getByText('Company settings saved.')).toBeVisible()
  await shot(page, '11-company-settings.png')
  await page.getByRole('link', { name: 'Manage team' }).click()
  await page.getByRole('button', { name: 'Create user' }).click()
  await page.getByLabel('First name').fill('Workflow')
  await page.getByLabel('Last name').fill('Employee')
  await page.getByLabel('Email address').fill('workflow-employee@example.com')
  await page.getByLabel('Initial password', { exact: true }).fill(process.env.E2E_TEST_PASSWORD!)
  await page.getByLabel('Confirm initial password').fill(process.env.E2E_TEST_PASSWORD!)
  await page.getByRole('button', { name: 'Save user' }).click()
  await expect(page.getByText('Team changes saved.')).toBeVisible()
  await shot(page, '12-team-management.png')

  await page.goto('/fleet')
  await page.getByRole('button', { name: 'Add truck' }).click()
  await page.getByLabel(/Unit number/).fill('FLOW-101')
  await page.getByLabel(/^Make/).fill('Example')
  await page.getByLabel(/^Model/).fill('Carrier')
  await page.getByLabel(/^Year/).fill('2024')
  await page.getByLabel('Average MPG').fill('10')
  await page.getByLabel('Fixed cost per day').fill('100')
  await page.getByLabel('Maintenance reserve per mile').fill('0.10')
  await page.getByLabel('Driver compensation type').selectOption('per_mile')
  await page.getByLabel('Driver compensation rate').fill('0.50')
  await page.getByRole('button', { name: 'Save truck' }).click()
  await expect(page.getByRole('heading', { name: 'FLOW-101' })).toBeVisible()
  await page.goto('/fleet')
  await expect(page.getByRole('row').filter({ hasText: 'FLOW-101' })).toBeVisible()
  await shot(page, '03-fleet.png')
  await page.goto('/customers')
  await page.getByRole('button', { name: 'Add customer' }).click()
  await page.getByLabel(/Company name/).fill('Fictional Workflow Broker')
  await page.getByRole('button', { name: 'Save customer' }).click()
  await expect(page.getByText('Customer created.')).toBeVisible()
  await shot(page, '04-customers.png')

  await page.goto('/rate-calculator')
  await chooseTruck(page, 'Truck')
  await page.getByLabel('Loaded miles').fill('400')
  await page.getByLabel('Deadhead miles').fill('50')
  await page.getByLabel('Repositioning miles').fill('50')
  await page.getByLabel('Trip duration (days)').fill('1')
  await page.getByLabel('Fuel price per gallon').fill('4')
  await page.getByLabel('Broker offer (optional)').fill('1100')
  await page.getByRole('button', { name: 'Calculate rate' }).click()
  await expect(page.getByRole('heading', { name: 'Rate estimate' })).toBeVisible()
  await shot(page, '10-rate-calculator.png')

  await page.goto('/loads')
  await page.getByRole('button', { name: 'Create load' }).click()
  await page.getByLabel(/^Load number/).fill('FLOW-LOAD-1')
  await page.getByRole('combobox', { name: /Customer \*/ }).selectOption({ label: 'Fictional Workflow Broker' })
  await chooseTruck(page, 'Assigned truck')
  await page.getByLabel(/^Pickup address/).fill('Fictional Origin')
  await page.getByLabel(/^Delivery address/).fill('Fictional Destination')
  await page.getByLabel(/^Freight rate/).fill('1000')
  await page.getByLabel('Additional charges').fill('100')
  await page.getByLabel('Loaded miles').fill('400')
  await page.getByLabel('Deadhead miles').fill('50')
  await page.getByLabel('Repositioning miles').fill('50')
  await page.getByRole('button', { name: 'Save load' }).click()
  await expect(page.getByRole('heading', { name: 'FLOW-LOAD-1' })).toBeVisible()
  const loadUrl = page.url()
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: 'Dispatch' }).click()
  await expect(page.getByRole('button', { name: 'Deliver' })).toBeVisible()
  await page.goto('/fleet')
  await expect(page.getByRole('row').filter({ hasText: 'FLOW-101' })).toContainText('dispatched')
  await page.goto(loadUrl)
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: 'Deliver' }).click()
  await expect(page.getByText('delivered', { exact: true })).toBeVisible()
  await shot(page, '06-delivered-load.png')
  await page.goto('/fleet')
  await expect(page.getByRole('row').filter({ hasText: 'FLOW-101' })).toContainText('available')
  await page.goto('/loads')
  await expect(page.getByRole('row').filter({ hasText: 'FLOW-LOAD-1' })).toBeVisible()
  await shot(page, '05-loads.png')

  await page.goto('/invoices')
  await page.getByRole('button', { name: 'Create invoice' }).click()
  await page.getByLabel('Delivered load *').selectOption({ label: 'FLOW-LOAD-1 — Fictional Workflow Broker' })
  await page.getByLabel('Invoice number *').fill('FLOW-INV-1')
  await page.getByLabel('Amount *', { exact: true }).fill('400')
  await page.getByRole('button', { name: 'Save invoice' }).click()
  await expect(page.getByRole('heading', { name: 'FLOW-INV-1' })).toBeVisible()
  const invoiceUrl = page.url()
  const invoiceId = new URL(invoiceUrl).pathname.split('/').pop()
  if (!invoiceId) throw new Error('Invoice ID was not present in the detail URL')
  const invoiceDetail = await page.request.get(`/api/v1/invoices/${invoiceId}`)
  expect((await invoiceDetail.json()).amount).toBe('400.00')
  const pdfResponse = await page.request.get(`/api/v1/invoices/${invoiceId}/pdf`)
  expect(pdfResponse.status()).toBe(200)
  expect(pdfResponse.headers()['content-type']).toBe('application/pdf')
  expect((await pdfResponse.body()).subarray(0, 5).toString()).toBe('%PDF-')

  await page.goto('/settings')
  await page.getByLabel('Company name').fill('Fictional Workflow Fleet Updated')
  await page.getByRole('button', { name: 'Save company' }).click()
  await expect(page.getByText('Company settings saved.')).toBeVisible()
  await page.goto(invoiceUrl)
  await page.getByRole('button', { name: 'Preview PDF' }).click()
  await expect(page.getByTitle('Invoice PDF preview')).toBeVisible()
  await expect(page.getByTitle('Invoice PDF preview')).toHaveAttribute('src', `/api/v1/invoices/${invoiceId}/pdf?disposition=inline`)
  await expect(page.getByText('If the preview is unavailable, download the PDF or open it in your browser’s PDF viewer.')).toBeVisible()
  await page.waitForTimeout(2000)
  await shot(page, '15-invoice-pdf-preview.png')
  const printPdfUrl = new URL(`/api/v1/invoices/${invoiceId}/pdf?disposition=inline`, process.env.E2E_BASE_URL!).href
  const downloads: Download[] = []
  const recordDownload = (download: Download) => downloads.push(download)
  page.once('popup', popup => popup.on('download', recordDownload))
  page.on('download', recordDownload)
  const [printPage, printPdfResponse] = await Promise.all([
    page.waitForEvent('popup'),
    page.context().waitForEvent('response', response =>
      response.url() === printPdfUrl && response.request().isNavigationRequest(),
    ),
    page.getByRole('button', { name: 'Open to print' }).click(),
  ])
  expect(printPdfResponse.status()).toBe(200)
  expect(printPdfResponse.headers()['content-type']).toBe('application/pdf')
  expect(printPdfResponse.request().frame().page()).toBe(printPage)
  const inlinePdf = await page.request.get(printPdfUrl)
  expect(inlinePdf.status()).toBe(200)
  expect(inlinePdf.headers()['content-type']).toBe('application/pdf')
  await expectWorkflowInvoicePdf(await inlinePdf.body())
  if (process.platform === 'linux' && !process.env.CHROME_PATH) {
    await expect.poll(() => ['', 'about:blank', printPdfUrl].includes(printPage.url())).toBe(true)
    if (printPage.url() !== printPdfUrl) {
      await expect.poll(() => downloads.length).toBe(1)
      expect(downloads[0].url()).toBe(printPdfUrl)
      expect(downloads[0].suggestedFilename()).toBe('invoice-FLOW-INV-1.pdf')
      const path = await downloads[0].path()
      if (!path) throw new Error('Headless PDF fallback download was not saved')
      await expectWorkflowInvoicePdf(await readFile(path))
      test.info().annotations.push({ type: 'pdf-viewer', description: 'Linux headless shell downloaded the inline PDF instead of exposing a native viewer.' })
    } else {
      expect(downloads).toEqual([])
    }
  } else {
    await expect(printPage).toHaveURL(printPdfUrl)
    expect(downloads).toEqual([])
  }
  if (process.env.E2E_SCREENSHOTS && printPage.url() === printPdfUrl) await printPage.screenshot({ path: join(process.env.E2E_SCREENSHOTS, '18-invoice-pdf-print.png') })
  await printPage.close()
  page.off('download', recordDownload)
  await page.getByRole('button', { name: 'Close PDF preview' }).click()
  const [invoiceDownload] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Download PDF' }).click(),
  ])
  expect(invoiceDownload.suggestedFilename()).toBe('invoice-FLOW-INV-1.pdf')
  const pdfPath = await invoiceDownload.path()
  if (!pdfPath) throw new Error('Invoice PDF download was not saved')
  expect((await readFile(pdfPath)).subarray(0, 5).toString()).toBe('%PDF-')
  await shot(page, '16-invoice-detail.png')

  await page.goto('/invoices')
  await page.getByRole('button', { name: 'Create invoice' }).click()
  await page.getByLabel('Delivered load *').selectOption({ label: 'FLOW-LOAD-1 — Fictional Workflow Broker' })
  await page.getByLabel('Invoice number *').fill('FLOW-INV-2')
  await page.getByLabel('Amount *', { exact: true }).fill('600')
  await page.getByRole('button', { name: 'Save invoice' }).click()
  await expect(page.getByRole('heading', { name: 'FLOW-INV-2' })).toBeVisible()
  const secondInvoiceUrl = page.url()

  await page.goto(invoiceUrl)
  for (const amount of ['100', '300']) {
    await page.getByRole('button', { name: 'Record payment' }).click()
    await page.getByLabel('Payment amount *').fill(amount)
    await page.getByRole('button', { name: 'Record payment' }).click()
    await expect(page.getByText('Payment recorded.')).toBeVisible()
    await expect(page.locator('dl').filter({ hasText: 'Outstanding balance' })).toContainText(amount === '100' ? '$300.00' : '$0.00')
  }
  await page.goto(secondInvoiceUrl)
  await page.getByRole('button', { name: 'Record payment' }).click()
  await page.getByLabel('Payment amount *').fill('600')
  await page.getByRole('button', { name: 'Record payment' }).click()
  await expect(page.getByText('Payment recorded.')).toBeVisible()
  await expect(page.locator('dl').filter({ hasText: 'Outstanding balance' })).toContainText('$0.00')
  await shot(page, '08-payment-history.png')
  await page.goto('/invoices')
  await expect(page.getByRole('row').filter({ hasText: 'FLOW-INV-1' })).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: 'FLOW-INV-2' })).toBeVisible()
  await shot(page, '07-invoices.png')

  await page.goto('/expenses')
  await expense(page, 'Fictional truck expense', '100', 'operating', 'truck')
  await expense(page, 'Fictional load expense', '20', 'operating', 'load')
  await expense(page, 'Fictional combined expense', '40', 'operating', 'both')
  await expense(page, 'Fictional company expense', '30', 'operating', 'company')
  await expense(page, 'Fictional principal', '100', 'financing_principal', 'company')
  await expense(page, 'Fictional capital', '200', 'capital_expenditure', 'company')
  await shot(page, '09-expenses.png')
  await page.goto('/dashboard')
  await expect(page.getByRole('heading', { name: 'Financial overview' })).toBeVisible()
  await expect(page.locator('.metric-card').filter({ hasText: 'Earned revenue' })).toContainText('$1,600.00')
  await expect(page.locator('.financial-strip > div').filter({ hasText: 'Operating expenses' })).toContainText('$190.00')
  await expect(page.locator('.financial-strip > div').filter({ hasText: 'Cash outflows' })).toContainText('$490.00')
  await expect(page.locator('.financial-strip > div').filter({ hasText: 'Recorded operating surplus' })).toContainText('$1,410.00')
  await shot(page, '02-dashboard.png')
  const summary = await (await page.request.get('/api/v1/dashboard/summary')).json()
  expect(Number(summary.financial.earned_revenue)).toBe(1600)
  expect(Number(summary.financial.invoiced_revenue)).toBe(1000)
  expect(Number(summary.financial.cash_collected)).toBe(1000)
  expect(Number(summary.financial.current_outstanding_receivables)).toBe(0)
  expect(Number(summary.financial.current_overdue_receivables)).toBe(0)
  expect(Number(summary.financial.operating_expenses)).toBe(190)
  expect(Number(summary.financial.financing_principal)).toBe(100)
  expect(Number(summary.financial.capital_expenditure)).toBe(200)
  expect(Number(summary.financial.financing_interest)).toBe(0)
  expect(Number(summary.financial.other_cash_outflow)).toBe(0)
  expect(Number(summary.financial.total_recorded_cash_outflows)).toBe(490)
  expect(Number(summary.financial.recorded_operating_surplus)).toBe(1410)
  const performance = await (await page.request.get('/api/v1/dashboard/trucks')).json()
  const truck = performance.items.find((item: { unit_number: string }) => item.unit_number === 'FLOW-101')
  expect(Number(truck.earned_revenue)).toBe(1100)
  expect(Number(truck.operating_expenses)).toBe(160)
  expect(Number(truck.known_complete_miles)).toBe(500)
  expect(Number(truck.revenue_per_mile)).toBe(2.2)
  expect(Number(truck.operating_cost_per_mile)).toBe(0.32)
  expect(Number(performance.unallocated_operating_expenses)).toBe(30)
  await page.reload()
  await expect(page.locator('.metric-card').filter({ hasText: 'Earned revenue' })).toContainText('$1,600.00')
  await page.getByLabel('Appearance').selectOption('dark')
  await shot(page, '14-dark-dashboard.png')
  await page.setViewportSize({ width: 768, height: 1024 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
  await page.setViewportSize({ width: 390, height: 844 })
  await shot(page, '13-mobile-dashboard.png')
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy()
  const screens = [
    ['/dashboard', 'Dashboard'], ['/fleet', 'Fleet'], ['/customers', 'Customers'], ['/loads', 'Loads'],
    ['/invoices', 'Invoices'], ['/expenses', 'Expenses'], ['/rate-calculator', 'Rate Calculator'],
    ['/settings', 'Settings'], ['/settings/users', 'Team management'],
  ] as const
  for (const theme of ['light', 'dark']) {
    await page.getByLabel('Appearance').selectOption(theme)
    for (const width of [390, 768, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      for (const [path, heading] of screens) {
        await page.goto(path)
        await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
          { message: `${heading} overflows at ${width}px in ${theme} theme` }).toBeTruthy()
      }
    }
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.locator('.user-menu summary').click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await login(page, 'workflow-employee@example.com')
  await page.goto(invoiceUrl)
  await expect(page.getByRole('button', { name: 'Record payment' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Preview PDF' }).click()
  await expect(page.getByTitle('Invoice PDF preview')).toBeVisible()
  await page.waitForTimeout(2000)
  await shot(page, '17-employee-invoice-pdf-preview.png')
  await page.getByRole('button', { name: 'Close PDF preview' }).click()
  await page.setViewportSize({ width: 390, height: 844 })
  const [mobileDownload] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: 'Download PDF' }).click(),
  ])
  expect(mobileDownload.suggestedFilename()).toBe('invoice-FLOW-INV-1.pdf')
  const mobilePdfPath = await mobileDownload.path()
  if (!mobilePdfPath) throw new Error('Mobile invoice PDF download was not saved')
  expect((await readFile(mobilePdfPath)).subarray(0, 5).toString()).toBe('%PDF-')
  expect((await page.request.get('/api/v1/users')).status()).toBe(403)
  expect((await page.request.get('/api/v1/dashboard/trucks')).status()).toBe(403)
})
