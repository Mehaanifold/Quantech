import { expect, test } from '@playwright/test';

test('manual quantities feed one applied portfolio into risk, classifier, allocations and liquidity', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Entry format', { exact: true }).selectOption('quantity');
  await page.getByLabel('Quantity · row 1', { exact: true }).fill('10');
  await page.getByLabel('Unit price (INR) · row 1', { exact: true }).fill('3000');
  await page.getByLabel('Quantity · row 2', { exact: true }).fill('20');
  await page.getByLabel('Unit price (INR) · row 2', { exact: true }).fill('1500');
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  const preview = page.getByTestId('portfolio-preview');
  await expect(preview).toContainText('₹60,000');
  await expect(preview).toContainText('50%');
  await page.getByRole('button', { name: 'Apply reviewed portfolio', exact: true }).click();
  await expect(page.getByTestId('current-portfolio-risk')).toContainText('252 sessions');
  await expect(page.getByLabel('Portfolio value (INR)', { exact: true })).toHaveValue('60000');
  await expect(page.getByLabel('Portfolio value (INR)', { exact: true })).not.toBeEditable();
  const classRequest = page.waitForRequest(r => r.url().endsWith('/api/portfolio/classify') && r.method() === 'POST');
  await page.getByRole('button', { name: 'Classify volatility', exact: true }).click();
  expect((await classRequest).postDataJSON().weights['TCS.NS']).toBe(.5);
  await expect(page.getByTestId('classification-result')).toBeVisible();
  await page.getByRole('button', { name: 'Compare allocations', exact: true }).click();
  await expect(page.getByTestId('allocation-result')).toBeVisible();
  const liquidityRequest = page.waitForRequest(r => r.url().endsWith('/api/portfolio/liquidity') && r.method() === 'POST');
  await page.getByRole('button', { name: 'Analyse liquidity', exact: true }).click();
  expect((await liquidityRequest).postDataJSON().positions_inr).toEqual({ 'HDFCBANK.NS': 30000, 'TCS.NS': 30000 });
  await expect(page.getByTestId('liquidity-result')).toBeVisible();
  await page.getByRole('button', { name: 'Edit applied holdings', exact: true }).click();
  // The canonical rows are sorted, so TCS is the second row in this edit.
  await page.getByLabel('Quantity · row 2', { exact: true }).fill('20');
  await expect(page.getByTestId('classification-result')).toBeVisible();
  await expect(page.getByTestId('active-portfolio')).toContainText('₹60,000');
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await page.getByRole('button', { name: 'Apply reviewed portfolio', exact: true }).click();
  await expect(page.getByTestId('active-portfolio')).toContainText('₹90,000');
  await expect(page.getByTestId('classification-result')).toHaveCount(0);
  await expect(page.getByTestId('allocation-result')).toHaveCount(0);
  await expect(page.getByTestId('liquidity-result')).toHaveCount(0);
});

test('CSV preview, duplicate errors and stale-review protection work on narrow screens', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Entry source', { exact: true }).selectOption('csv');
  const file = page.getByLabel('Portfolio CSV file', { exact: true });
  await file.setInputFiles({ name: 'holdings.csv', mimeType: 'text/csv',
    buffer: Buffer.from('\ufeffticker,value_inr\r\nTCS.NS,60000\r\nHDFCBANK.NS,40000\r\n') });
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await expect(page.getByTestId('portfolio-preview')).toContainText('₹1,00,000');
  await page.getByLabel('Portfolio valuation date', { exact: true }).fill('2026-12-08');
  await expect(page.getByTestId('portfolio-preview')).toHaveCount(0);
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await expect(page.getByTestId('portfolio-preview')).toContainText('tools are disabled for this date');
  await file.setInputFiles({ name: 'duplicate.csv', mimeType: 'text/csv',
    buffer: Buffer.from('ticker,value_inr\nTCS.NS,60\n tcs.ns ,40\n') });
  await expect(page.getByTestId('portfolio-preview')).toHaveCount(0);
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Row 3');
  await expect(page.getByRole('alert')).toContainText('Duplicate TCS.NS');
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
});

test('unsupported model sleeves stay in imported portfolio and remain usable in stress analysis', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Entry source', { exact: true }).selectOption('csv');
  await page.getByLabel('Portfolio CSV file', { exact: true }).setInputFiles({ name: 'mixed.csv', mimeType: 'text/csv',
    buffer: Buffer.from('ticker,value_inr\nTCS.NS,60000\nLIQUIDBEES.NS,40000\n') });
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await page.getByRole('button', { name: 'Apply reviewed portfolio', exact: true }).click();
  await expect(page.getByTestId('active-portfolio')).toContainText('LIQUIDBEES.NS');
  await expect(page.getByRole('button', { name: 'Classify volatility', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Compare allocations', exact: true })).toHaveCount(0);
  await expect(page.getByTestId('current-portfolio-risk')).toContainText('holdings are retained in full');
  await page.getByLabel('Scenario preset').selectOption('it_selloff');
  await page.getByRole('button', { name: 'Run sector crash', exact: true }).click();
  await expect(page.getByTestId('stress-result')).toContainText('LIQUIDBEES.NS');
  await page.getByRole('button', { name: 'Clear applied portfolio', exact: true }).click();
  await expect(page.getByTestId('active-portfolio')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Classify volatility', exact: true })).toBeEnabled();
});

test('weight CSV requires capital and invalid UTF-8 is rejected before review', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Entry source', { exact: true }).selectOption('csv');
  await page.getByLabel('Entry format', { exact: true }).selectOption('weight');
  await page.getByLabel('Weight portfolio value (INR)', { exact: true }).fill('250000');
  const file = page.getByLabel('Portfolio CSV file', { exact: true });
  await file.setInputFiles({ name: 'weights.csv', mimeType: 'text/csv',
    buffer: Buffer.from('ticker,weight_percent\nTCS.NS,60\nHDFCBANK.NS,40\n') });
  await page.getByRole('button', { name: 'Review portfolio', exact: true }).click();
  await expect(page.getByTestId('portfolio-preview')).toContainText('₹2,50,000');
  await file.setInputFiles({ name: 'invalid.csv', mimeType: 'text/csv', buffer: Buffer.from([0xff, 0xfe, 0x00]) });
  await expect(page.getByTestId('portfolio-preview')).toHaveCount(0);
  await expect(page.getByRole('alert')).toContainText('valid UTF-8');
});
