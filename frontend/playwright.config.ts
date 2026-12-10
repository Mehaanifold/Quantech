import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  // Bound concurrent full-dashboard/model loads on development and CI machines.
  workers: 2,
  use: {
    baseURL: 'http://127.0.0.1:5173',
    launchOptions: process.platform === 'win32' ? { channel: 'chrome' } : {},
  },
  webServer: {
    command: 'python scripts/dev.py',
    cwd: '..',
    url: 'http://127.0.0.1:5173/api/health',
    reuseExistingServer: !process.env.CI,
  },
});
