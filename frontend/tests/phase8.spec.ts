import { expect, test } from '@playwright/test';

test('seeded simulations compare generators, show sampling intervals and clear stale inputs', async ({ page }) => {
  await page.goto('/');
  const panel = page.getByTestId('phase8-research');
  await panel.getByRole('button', { name: 'Run simulations', exact: true }).click();
  const result = panel.getByTestId('simulation-result');
  await expect(result).toContainText('gaussian');
  await expect(result).toContainText('block bootstrap');
  await expect(result.getByRole('img', { name: 'Simulated pointwise INR percentile bands', exact: true })).toBeVisible();
  await result.getByText('gaussian sampling and path diagnostics', { exact: true }).click();
  await expect(result).toContainText('2000 paths · seed 42');
  await expect(result).toContainText('sampling interval');
  await panel.getByLabel('Simulation seed', { exact: true }).fill('7');
  await expect(result).toHaveCount(0);
  await panel.getByRole('button', { name: 'Run simulations', exact: true }).click();
  await expect(result).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
});

test('historical replay uses the applied capital and distinguishes uncovered events', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await page.getByRole('button', { name: 'Apply reviewed portfolio', exact: true }).click();
  const panel = page.getByTestId('phase8-research');
  await expect(panel).toContainText('Uses the applied portfolio positions');
  const requested = page.waitForRequest(r => r.url().endsWith('/api/portfolio/replay') && r.method() === 'POST');
  await panel.getByRole('button', { name: 'Replay historical event', exact: true }).click();
  expect((await requested).postDataJSON().positions_inr).toEqual({ 'HDFCBANK.NS': 40000, 'TCS.NS': 60000 });
  const result = panel.getByTestId('replay-result');
  await expect(result).toContainText('COVID-19 crash');
  await expect(result.getByRole('img', { name: 'Historical event replay growth of 100', exact: true })).toBeVisible();
  await expect(result).toContainText('TCS.NS');
  await panel.getByLabel('Historical event', { exact: true }).selectOption('financial_crisis_2008');
  await expect(result).toHaveCount(0);
  await panel.getByRole('button', { name: 'Replay historical event', exact: true }).click();
  await expect(result).toContainText('Historical event unavailable');
  await expect(result).toContainText('outside the reviewed price calendar');
});

test('filtered regime history has an accessible cursor and independent recovery', async ({ page }) => {
  await page.route('**/api/market/regimes**', route => route.fulfill({ status: 503, contentType: 'application/json',
    body: JSON.stringify({ detail: { message: 'Build the offline market regime report first.' } }) }));
  await page.goto('/');
  const panel = page.getByTestId('phase8-research');
  await expect(panel).toContainText('Build the offline market regime report first');
  await panel.getByRole('button', { name: 'Run simulations', exact: true }).click();
  await expect(panel.getByTestId('simulation-result')).toBeVisible();
  await page.unroute('**/api/market/regimes**');
  await panel.getByRole('button', { name: 'Retry market regimes', exact: true }).click();
  const result = panel.getByTestId('regime-result');
  await expect(result).toContainText('hmm filtered');
  await expect(result.getByRole('img', { name: 'Forward-filtered market state probabilities', exact: true })).toBeVisible();
  const cursor = result.getByLabel('Inspect market regime session', { exact: true });
  await cursor.focus();
  await cursor.press('Home');
  await expect(cursor).toHaveValue('0');
  await expect(result).toContainText('Training through');
});

test('unsupported portfolio sleeves disable simulation and retain market-only regimes', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Entry source', { exact: true }).selectOption('csv');
  await page.getByLabel('Portfolio CSV file', { exact: true }).setInputFiles({ name: 'mixed.csv', mimeType: 'text/csv',
    buffer: Buffer.from('ticker,value_inr\nTCS.NS,60000\nLIQUIDBEES.NS,40000\n') });
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await page.getByRole('button', { name: 'Apply reviewed portfolio', exact: true }).click();
  const panel = page.getByTestId('phase8-research');
  await expect(panel.getByRole('button', { name: 'Run simulations', exact: true })).toBeDisabled();
  await expect(panel).toContainText('no sleeve is dropped');
  await expect(panel.getByTestId('regime-result')).toBeVisible();
  await panel.getByRole('button', { name: 'Replay historical event', exact: true }).click();
  await expect(panel.getByTestId('replay-result')).toContainText('No verified replay prices for: LIQUIDBEES.NS');
});
