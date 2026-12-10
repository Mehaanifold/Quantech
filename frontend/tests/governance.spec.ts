import { expect, test } from '@playwright/test';

test('applied exposure breaches and measured model trust are visible', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await page.getByRole('button', { name: 'Apply reviewed portfolio', exact: true }).click();
  const panel = page.getByTestId('governance-panel');
  const assessment = panel.getByTestId('governance-assessment');
  await expect(assessment).toContainText('Exposure status · breached');
  await expect(panel).toContainText('No production model approval');
  await expect(panel).toContainText('probabilities uncalibrated');
  await expect(panel).toContainText('Persistence later-holdout');
  await expect(assessment.getByRole('row').filter({ hasText: 'maximum asset weight' })).toContainText('60%');
  await panel.getByText('Data quality and source integrity', { exact: true }).click();
  await expect(panel).toContainText('Verified debt/liquid total returns');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
});

test('strict production requirement blocks classifier and switching controls clears old results', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Classify volatility', exact: true }).click();
  await expect(page.getByTestId('classification-result')).toBeVisible();
  const panel = page.getByTestId('governance-panel');
  await panel.getByLabel('Governance mode', { exact: true }).selectOption('enforce');
  await expect(page.getByTestId('classification-result')).toHaveCount(0);
  await panel.getByRole('checkbox', { name: 'Require production-approved classifier in enforce mode', exact: true }).check();
  const request = page.waitForRequest(r => r.url().endsWith('/api/portfolio/classify') && r.method() === 'POST');
  await page.getByRole('button', { name: 'Classify volatility', exact: true }).click();
  expect((await request).headers()['x-quantech-require-production-model']).toBe('true');
  await expect(page.getByRole('alert')).toContainText('requires a production-approved model');
  await expect(page.getByTestId('classification-result')).toHaveCount(0);
  await panel.getByRole('checkbox', { name: 'Require production-approved classifier in enforce mode', exact: true }).uncheck();
  await page.getByRole('button', { name: 'Classify volatility', exact: true }).click();
  await expect(page.getByTestId('classification-result')).toBeVisible();
});

test('enforced exposure policy tightens optimizer request overrides', async ({ page }) => {
  await page.goto('/');
  const panel = page.getByTestId('governance-panel');
  await panel.getByLabel('Governance mode', { exact: true }).selectOption('enforce');
  await panel.getByLabel('Exposure policy', { exact: true }).selectOption('conservative');
  await page.getByLabel('Allocation profile', { exact: true }).selectOption('High');
  await page.getByLabel('Maximum asset weight override (%)', { exact: true }).fill('100');
  await page.getByLabel('Maximum sector weight override (%)', { exact: true }).fill('100');
  await page.getByLabel('Annualized volatility ceiling override (%)', { exact: true }).fill('80');
  const response = page.waitForResponse(r => r.url().endsWith('/api/portfolio/recommend') && r.request().method() === 'POST');
  await page.getByRole('button', { name: 'Compare allocations', exact: true }).click();
  const data = await (await response).json();
  expect(data.constraints.max_asset).toBe(.25);
  expect(data.constraints.max_sector).toBe(.4);
  await expect(page.getByTestId('allocation-result')).toBeVisible();
});

test('missing governance evidence is explicit and retries without hiding research views', async ({ page }) => {
  await page.route('**/api/governance/status', route => route.fulfill({ status: 503, contentType: 'application/json',
    body: JSON.stringify({ detail: { message: 'Governance evidence could not be reviewed.' } }) }));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Governance review unavailable', exact: true })).toBeVisible();
  await expect(page.getByTestId('backtest-dashboard')).toBeVisible();
  await page.unroute('**/api/governance/status');
  await page.getByRole('button', { name: 'Retry governance evidence', exact: true }).click();
  await expect(page.getByTestId('governance-panel')).toContainText('Research only');
});

test('published policy defaults initialize actual analytical request controls', async ({ page }) => {
  await page.route('**/api/governance/status', async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.policy.default_mode = 'enforce';
    data.policy.default_profile = 'conservative';
    await route.fulfill({ response, json: data });
  });
  await page.goto('/');
  await expect(page.getByLabel('Governance mode', { exact: true })).toHaveValue('enforce');
  await expect(page.getByLabel('Exposure policy', { exact: true })).toHaveValue('conservative');
  const request = page.waitForRequest(r => r.url().endsWith('/api/portfolio/recommend') && r.method() === 'POST');
  await page.getByRole('button', { name: 'Compare allocations', exact: true }).click();
  const headers = (await request).headers();
  expect(headers['x-quantech-governance-mode']).toBe('enforce');
  expect(headers['x-quantech-governance-profile']).toBe('conservative');
});
