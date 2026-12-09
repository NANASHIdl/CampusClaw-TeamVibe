import { defineConfig } from '@playwright/test'

const deployedUrl = process.env.PLAYWRIGHT_BASE_URL
const localUrl = 'http://127.0.0.1:4173'

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  use: { baseURL: deployedUrl || localUrl },
  webServer: deployedUrl
    ? undefined
    : {
        command: 'npm run dev -- --host 127.0.0.1 --port 4173 --strictPort',
        url: localUrl,
        reuseExistingServer: false,
      },
})
