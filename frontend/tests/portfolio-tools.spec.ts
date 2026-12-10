import { expect, test } from '@playwright/test';

const money = (value: number) => new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
}).format(value);

test('liquidity and sector scenarios use the edited portfolio and reset old results', async ({ page, request }) => {
  const options = await (await request.get('/api/portfolio/tools')).json();
  const scenario = options.scenarios.find((s: { id: string }) => s.id === 'combined_sector_crash');
  const expected = await (await request.post('/api/stress/sectors', {
    data: { positions_inr: options.example_positions_inr, shocks: scenario.shocks },
  })).json();
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Liquidity and sector stress', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Analyse liquidity', exact: true }).click();
  const liquidity = page.getByTestId('liquidity-result');
  await expect(liquidity).toContainText('100%');
  await expect(liquidity).toContainText('NSE EQ bhavcopy');
  await page.getByLabel('Scenario preset').selectOption('combined_sector_crash');
  await page.getByRole('button', { name: 'Run sector crash', exact: true }).click();
  await expect(page.getByTestId('stress-result')).toContainText(money(expected.mapped_pnl_inr));
  await expect(page.getByTestId('stress-result')).toContainText(money(expected.post_shock_value_inr));
  await page.getByLabel('TCS.NS', { exact: true }).fill('600000');
  await expect(page.getByTestId('liquidity-result')).toHaveCount(0);
  await expect(page.getByTestId('stress-result')).toHaveCount(0);
  await page.getByRole('button', { name: 'Run sector crash', exact: true }).click();
  await expect(page.getByTestId('stress-result')).toContainText(money(expected.mapped_pnl_inr - 75000));
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
});

test('volume drought changes capacity and uncovered dates show unknown liquidity', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('HDFCBANK.NS', { exact: true }).fill('10000000000');
  await page.getByRole('button', { name: 'Analyse liquidity', exact: true }).click();
  const result = page.getByTestId('liquidity-result');
  const row = result.getByRole('row').filter({ hasText: 'HDFCBANK.NS' });
  const initialCapacity = await row.locator('td').first().textContent();
  await page.getByLabel('Available trading volume (%)', { exact: true }).fill('50');
  await expect(result).toHaveCount(0);
  await page.getByRole('button', { name: 'Analyse liquidity', exact: true }).click();
  await expect(row.locator('td').first()).not.toHaveText(initialCapacity!);
  await page.getByLabel('Liquidity as-of date', { exact: true }).fill('2026-12-10');
  await page.getByRole('button', { name: 'Analyse liquidity', exact: true }).click();
  await expect(result).toContainText('Twenty verified sessions ending on the requested date are unavailable.');
  await expect(result).toContainText('0%');
});
