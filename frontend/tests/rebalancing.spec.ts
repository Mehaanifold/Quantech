import { expect, test } from '@playwright/test';

test('allocation comparison includes HRP, minimum variance and infeasible states', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Compare allocations', exact: true }).click();
  const result = page.getByTestId('allocation-result');
  await expect(result).toBeVisible();
  await expect(result).toContainText('minimum variance');
  await expect(result).toContainText('hrp');
  await page.getByLabel('Maximum asset weight override (%)', { exact: true }).fill('1');
  await expect(result).toHaveCount(0);
  await page.getByRole('button', { name: 'Compare allocations', exact: true }).click();
  await expect(result).toContainText('infeasible');
});

test('counterfactual reports infeasibility and independently scored successful changes', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Find rebalancing', exact: true }).click();
  const result = page.getByTestId('counterfactual-result');
  await expect(result).toContainText('Rebalancing not found');
  await expect(result).toContainText('no verified feasible allocation');
  await page.getByLabel('Annualized volatility ceiling override (%)', { exact: true }).fill('18');
  await expect(result).toHaveCount(0);
  await page.getByRole('button', { name: 'Find rebalancing', exact: true }).click();
  await expect(result).toContainText('Qualifying rebalancing found');
  await expect(result).toContainText('Final constraints satisfied');
  await result.getByText('Examined turnover versus target probability', { exact: true }).click();
  await expect(result.getByRole('img', { name: 'Examined turnover versus target probability' })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.getByLabel('TCS.NS weight (%)', { exact: true }).fill('20');
  await expect(result).toHaveCount(0);
});

test('already-target portfolio with every holding locked requires zero trades', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Target volatility tier', { exact: true }).selectOption('Medium');
  await page.getByLabel('Maximum one-way turnover (%)', { exact: true }).fill('0');
  for (const checkbox of await page.getByRole('checkbox', { name: /^Lock / }).all()) await checkbox.check();
  await page.getByRole('button', { name: 'Find rebalancing', exact: true }).click();
  await expect(page.getByTestId('counterfactual-result')).toContainText('Qualifying rebalancing found');
  await expect(page.getByTestId('counterfactual-result')).toContainText('No net trades.');
});
