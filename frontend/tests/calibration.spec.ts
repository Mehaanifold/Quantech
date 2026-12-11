import { expect, test } from '@playwright/test';

test('calibration evidence distinguishes reused audit and pending final test', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Calibration research and final evaluation', exact: true })).toBeVisible();
  await expect(page.getByTestId('final-evaluation-status')).toContainText('pending future labels');
  await page.getByText('Measured probability validation', { exact: true }).click();
  await expect(page.getByText('These scores are not an untouched final test.', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Classify calibrated candidate', exact: true }).click();
  const result = page.getByTestId('calibrated-classification');
  await expect(result).toBeVisible();
  await expect(result).toContainText('Calibrated probability');
  await expect(result).toContainText('Separate research candidate');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.getByLabel('TCS.NS weight (%)', { exact: true }).fill('50');
  await expect(result).toHaveCount(0);
});

test('calibration evidence retries independently of legacy classifier', async ({ page }) => {
  await page.route('**/api/model/calibration', route => route.fulfill({ status: 503, contentType: 'application/json',
    body: JSON.stringify({ detail: { message: 'Calibrated research evidence is unavailable.' } }) }));
  await page.goto('/');
  await expect(page.getByText('Calibrated research evidence is unavailable.', { exact: false })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Classify volatility', exact: true })).toBeVisible();
  await page.unroute('**/api/model/calibration');
  await page.getByRole('button', { name: 'Retry calibration evidence', exact: true }).click();
  await expect(page.getByTestId('final-evaluation-status')).toContainText('pending future labels');
});
