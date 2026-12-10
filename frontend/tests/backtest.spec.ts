import { expect, test } from '@playwright/test';

test('backtest windows, net growth, uncertainty and execution audit are usable', async ({ page }) => {
  await page.goto('/');
  const panel = page.getByTestId('backtest-dashboard');
  await expect(panel).toBeVisible();
  await expect(panel).toContainText('not an untouched final holdout');
  await expect(panel.getByRole('img', { name: 'Out-of-sample growth', exact: true })).toBeVisible();
  const cursor = panel.getByLabel('Inspect backtest session', { exact: true }).first();
  await cursor.focus();
  await cursor.press('Home');
  await cursor.press('ArrowRight');
  await expect(cursor).toHaveValue('1');
  await panel.getByLabel('Backtest chart', { exact: true }).selectOption('drawdown');
  await expect(panel.getByRole('img', { name: 'Out-of-sample drawdown', exact: true })).toBeVisible();
  await panel.getByLabel('Inspect backtest strategy', { exact: true }).selectOption('minimum_variance');
  await panel.getByText('Decision and execution audit', { exact: true }).click();
  await expect(panel).toContainText('execution turnover rejected');
  await panel.getByLabel('Backtest window', { exact: true }).selectOption('window-3');
  await expect(panel).toContainText('25 test returns');
  await expect(panel).toContainText('This window is too short');
  await panel.getByLabel('Inspect backtest strategy', { exact: true }).selectOption('counterfactual');
  await expect(panel).toContainText('no feasible allocation');
  await expect(panel).toContainText('2026-11-03');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
});

test('missing backtest artifact supports retry and leaves existing tools available', async ({ page }) => {
  await page.route('**/api/backtest/report', route => route.fulfill({ status: 503,
    contentType: 'application/json', body: JSON.stringify({ detail: { message: 'Build the offline backtest report first.' } }) }));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Backtest report unavailable' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Compare allocations', exact: true })).toBeVisible();
  await page.unroute('**/api/backtest/report');
  await page.getByRole('button', { name: 'Retry backtests', exact: true }).click();
  await expect(page.getByTestId('backtest-dashboard')).toBeVisible();
});
