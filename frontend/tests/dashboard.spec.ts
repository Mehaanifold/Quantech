import { expect, test } from '@playwright/test';

test('real report switches windows and fits a narrow viewport', async ({ page, request }) => {
  const response = await request.get('/api/risk/report');
  expect(response.ok()).toBeTruthy();
  const report = await response.json();
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Portfolio risk', exact: true })).toBeVisible();
  const selection = page.getByLabel('Observation window');
  await selection.selectOption('0');
  const window = report.contiguous_window_reports[0];
  const formatted = new Intl.NumberFormat('en-IN', { style: 'percent', maximumFractionDigits: 2 })
    .format(window.portfolio.annualized_return);
  await expect(page.locator('.cards article').first()).toContainText(formatted);
  await expect(page.getByRole('heading', { name: 'Data validation', exact: true })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
});

test('missing risk report leaves validation usable and supports retry', async ({ page }) => {
  let unavailable = true;
  await page.route('**/api/risk/report', async route => {
    if (unavailable) {
      await route.fulfill({ status: 503, contentType: 'application/json',
        body: JSON.stringify({ detail: { message: 'Build the offline research reports first.' } }) });
    } else await route.continue();
  });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Risk report unavailable' })).toBeVisible();
  await expect(page.getByText('Snapshot hashes', { exact: true })).toBeVisible();
  unavailable = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: 'Portfolio risk', exact: true })).toBeVisible();
});
