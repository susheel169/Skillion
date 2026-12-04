import { defineConfig } from '@playwright/test'
import { resolve } from 'node:path'

const frontend = 'http://127.0.0.1:4173'
const backend = 'http://127.0.0.1:8011'
const testDatabase = process.env.SKILLION_E2E_DB_NAME
if (!testDatabase?.endsWith('_test') || testDatabase === process.env.SKILLION_DB_NAME) {
  throw new Error('Set SKILLION_E2E_DB_NAME to a separate, migrated PostgreSQL database ending in _test.')
}

const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : './.venv/bin/python'

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  use: {
    baseURL: frontend,
    browserName: 'chromium',
    launchOptions: { executablePath: process.env.SKILLION_TEST_CHROMIUM_PATH },
  },
  webServer: [
    {
      command: `${python} -m uvicorn --factory app.main:create_app --host 127.0.0.1 --port 8011 --no-proxy-headers`,
      cwd: resolve('../backend'),
      url: `${backend}/api/v1/health`,
      env: {
        SKILLION_DB_NAME: testDatabase,
        SKILLION_ENVIRONMENT: 'development',
        SKILLION_COOKIE_SECURE: 'false',
        SKILLION_ALLOWED_ORIGINS: JSON.stringify([frontend]),
      },
      reuseExistingServer: false,
    },
    {
      command: 'npm run preview -- --host 127.0.0.1',
      url: frontend,
      env: { SKILLION_API_PROXY_TARGET: backend },
      reuseExistingServer: false,
    },
  ],
})
