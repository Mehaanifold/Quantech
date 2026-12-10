import { expect, test } from '@playwright/test';

test('latest-session classifier shows probabilities and additive explanations', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Predicted 20-day volatility tier', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Classify volatility', exact: true }).click();
  const result = page.getByTestId('classification-result');
  await expect(result).toBeVisible();
  await expect(result).toContainText('Raw class margin (logit units)');
  await page.getByLabel('Explain class', { exact: true }).selectOption('High');
  await expect(result.getByRole('heading', { name: 'SHAP explanation · High', exact: true })).toBeVisible();
  await expect(result.getByRole('img', { name: 'High SHAP waterfall in raw class margin units' })).toBeVisible();
  await result.getByText('Feature values and additive check', { exact: true }).click();
  await expect(result).toContainText('Additivity error');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.getByLabel('TCS.NS weight (%)', { exact: true }).fill('50');
  await expect(result).toHaveCount(0);
  await page.getByRole('button', { name: 'Classify volatility', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Enter nonnegative weights totaling 100%.');
});

test('missing classifier artifact has a retry state while portfolio tools stay usable', async ({ page }) => {
  await page.route('**/api/model/status', route => route.fulfill({
    status: 503, contentType: 'application/json',
    body: JSON.stringify({ detail: { message: 'Build the offline classifier artifacts first.' } }),
  }));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Volatility classifier unavailable' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Analyse liquidity', exact: true })).toBeVisible();
  await page.unroute('**/api/model/status');
  await page.getByRole('button', { name: 'Retry classifier', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Classify volatility', exact: true })).toBeVisible();
});
