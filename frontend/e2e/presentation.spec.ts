import { expect, test } from '@playwright/test'

test('PUI-01、PUI-02 按步完成样例演示，追问可查出处与历史', async ({ page }) => {
  await page.goto('/login')
  const start = page.getByRole('button', { name: '开始功能演示' })
  await expect(start).toBeVisible()

  const businessRequests: string[] = []
  page.on('request', (request) => {
    const { pathname } = new URL(request.url())
    if (pathname.startsWith('/api/') || pathname.startsWith('/health')) {
      businessRequests.push(`${request.method()} ${pathname}`)
    }
  })
  await start.click()

  const next = page.getByRole('button', { name: '下一步', exact: true })
  for (let step = 1; step < 10; step++) {
    await expect(page.getByText(`步骤 ${step} / 11`, { exact: false })).toBeVisible()
    if (step === 8) await page.getByRole('link', { name: '检索', exact: true }).click()
    if (step === 9) await page.getByRole('link', { name: '提问助手', exact: true }).click()
    await next.click()
  }

  await expect(page.getByText('步骤 10 / 11', { exact: false })).toBeVisible()
  await expect(next).toBeEnabled()
  const messages = page.locator('.cc-ask__messages article')
  await expect(messages).toHaveCount(2)
  await expect(messages.nth(0)).toHaveText('本班资料如何保证跨班隔离与出处回溯？')
  await expect(messages.nth(1)).toContainText('演示讲义中与这个问题相关的内容')

  await page.getByRole('textbox').fill('如何做自测？')
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(messages).toHaveCount(4)
  await expect(messages.nth(2)).toHaveText('如何做自测？')
  await expect(messages.nth(3)).toContainText('生成随堂自测题')
  await expect(page.getByRole('button', { name: '发送', exact: true })).toBeVisible()
  await messages.nth(3).getByText('出处（1）', { exact: true }).click()
  await expect(messages.nth(3).getByText(/《CampusClaw 演示讲义》/)).toBeVisible()
  await expect(messages.nth(3).locator('.cc-ask__citation-snippet')).toContainText('生成随堂自测题')

  await page.getByRole('link', { name: '本班资料', exact: true }).click()
  await page.getByRole('link', { name: '提问助手', exact: true }).click()
  await page.getByRole('button', { name: /本班资料如何保证跨班隔离/ }).click()
  await expect(messages).toHaveCount(4)
  await expect(messages.nth(3)).toContainText('生成随堂自测题')

  await next.click()
  await expect(page).toHaveURL(/\/health$/)
  await expect(page.getByText('步骤 11 / 11', { exact: false })).toBeVisible()
  await expect(page.getByText('演示完成', { exact: true })).toBeVisible()
  expect(businessRequests).toEqual([])

  await page.getByRole('button', { name: '关闭', exact: true }).click()
  await expect(page).toHaveURL(/\/login$/)
  await expect(start).toBeVisible()
})
