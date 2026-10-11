import { test, expect } from '@playwright/test';

const BASE_URL = 'http://localhost:22999';
const ADMIN_NIK = '000000';
const ADMIN_PASSWORD = 'opsda';
const TARGET_NAMA = 'Desi Widya Yanti';
const TARGET_DATE = '2026-06-02';

test('Perbaikan Detail: save cuti for Desi Widya Yanti on 2026-06-02', async ({ page }) => {
  // Capture console logs and errors
  const consoleLogs: string[] = [];
  const consoleErrors: string[] = [];
  const networkErrors: string[] = [];
  const rpcRequests: { url: string; payload: any }[] = [];
  const rpcResponses: { url: string; status: number; body: any }[] = [];

  page.on('console', (msg) => {
    const text = msg.text();
    consoleLogs.push(`[${msg.type()}] ${text}`);
    if (msg.type() === 'error') consoleErrors.push(text);
  });

  page.on('pageerror', (err) => {
    consoleErrors.push(`PAGE ERROR: ${err.message}`);
  });

  page.on('request', (req) => {
    if (req.url().includes('/rest/v1/rpc/')) {
      try {
        rpcRequests.push({ url: req.url(), payload: req.postDataJSON() });
      } catch (e) {
        rpcRequests.push({ url: req.url(), payload: req.postData() });
      }
    }
  });

  page.on('response', async (res) => {
    if (res.url().includes('/rest/v1/rpc/')) {
      try {
        const body = await res.text();
        rpcResponses.push({ url: res.url(), status: res.status(), body: body.slice(0, 500) });
      } catch (e) {
        rpcResponses.push({ url: res.url(), status: res.status(), body: '<unreadable>' });
      }
    }
  });

  // Step 1: Login
  console.log('=== Step 1: Login as admin ===');
  await page.goto(BASE_URL);
  await page.waitForLoadState('networkidle');

  const loginNik = page.locator('input[name="nik"], input[placeholder*="NIK"], input[type="text"]').first();
  const loginPass = page.locator('input[type="password"]').first();
  await loginNik.fill(ADMIN_NIK);
  await loginPass.fill(ADMIN_PASSWORD);
  await page.locator('button:has-text("Login"), button:has-text("Masuk")').first().click();
  await page.waitForLoadState('networkidle');
  console.log('Login submitted, current URL:', page.url());

  // Step 2: Navigate to Perbaikan Detail
  console.log('=== Step 2: Navigate to Perbaikan Detail ===');
  const menuItem = page.locator('text="Perbaikan Detail"').first();
  await menuItem.waitFor({ timeout: 10000 });
  await menuItem.click();
  await page.waitForLoadState('networkidle');
  console.log('Navigated to Perbaikan Detail, URL:', page.url());

  // Step 3: Set date range
  console.log('=== Step 3: Set date range 2026-06-01 to 2026-06-30 ===');
  const startInput = page.locator('input[type="date"]').first();
  const endInput = page.locator('input[type="date"]').nth(1);
  await startInput.fill('2026-06-01');
  await endInput.fill('2026-06-30');
  await page.waitForTimeout(2000);
  await page.waitForLoadState('networkidle');

  // Step 4: Search for Desi Widya Yanti
  console.log('=== Step 4: Search for target employee ===');
  const searchInput = page.locator('input[placeholder*="filter"], input[placeholder*="Cari"]').first();
  await searchInput.fill(TARGET_NAMA);
  await page.waitForTimeout(2000);
  await page.waitForLoadState('networkidle');

  // Take screenshot of current state
  await page.screenshot({ path: '/tmp/perbaikan-1-before-click.png', fullPage: true });

  // Step 5: Find the row for Desi Widya Yanti
  console.log('=== Step 5: Find cell for 2026-06-02 ===');
  const row = page.locator(`tr:has-text("${TARGET_NAMA}")`).first();
  const rowCount = await row.count();
  console.log('Found row count:', rowCount);

  if (rowCount === 0) {
    throw new Error(`Row for ${TARGET_NAMA} not found`);
  }

  // Get the day number for 2026-06-02 = day "02"
  // The cell is the 3rd td in the row (after Nama and NIK)
  // We need to find the column for 02 (day 2 of June)
  const cells = row.locator('td');
  const cellCount = await cells.count();
  console.log('Total cells in row:', cellCount);

  // Days 1-30, so day 02 is at index 2 (after Nama=0, NIK=1)
  const targetCell = cells.nth(2);
  await targetCell.scrollIntoViewIfNeeded();
  const cellText = await targetCell.textContent();
  console.log('Target cell text:', cellText);

  // Step 6: Click cell to enter edit mode
  console.log('=== Step 6: Click cell to enter edit mode ===');
  await targetCell.click();
  await page.waitForTimeout(1000);
  await page.screenshot({ path: '/tmp/perbaikan-2-edit-mode.png', fullPage: true });

  // Step 7: Select "cuti" radio
  console.log('=== Step 7: Select cuti radio ===');
  const cutiRadio = page.locator('input[type="radio"][name="saType"]').nth(2);
  await cutiRadio.check();
  await page.waitForTimeout(500);
  await page.screenshot({ path: '/tmp/perbaikan-3-cuti-selected.png', fullPage: true });

  // Step 8: Click Simpan
  console.log('=== Step 8: Click Simpan ===');
  const simpanBtn = page.locator('button:has-text("Simpan")').first();
  await simpanBtn.click();
  await page.waitForTimeout(3000);
  await page.screenshot({ path: '/tmp/perbaikan-4-after-save.png', fullPage: true });

  // Step 9: Check status message
  console.log('=== Step 9: Check status message ===');
  const statusBanner = page.locator('.status-banner').first();
  const statusText = await statusBanner.textContent().catch(() => 'NO_BANNER');
  const statusTone = await statusBanner.getAttribute('class').catch(() => 'NO_CLASS');
  console.log('Status banner text:', statusText);
  console.log('Status banner class:', statusTone);

  // Step 10: Report findings
  console.log('\n========== TEST REPORT ==========');
  console.log('\n--- Console Logs ---');
  consoleLogs.forEach((l) => console.log(l));
  console.log('\n--- Console Errors ---');
  consoleErrors.forEach((e) => console.log(e));
  console.log('\n--- RPC Requests ---');
  rpcRequests.forEach((r) => console.log(JSON.stringify(r, null, 2)));
  console.log('\n--- RPC Responses ---');
  rpcResponses.forEach((r) => console.log(JSON.stringify(r, null, 2)));

  // Assert: there should be a success or error message
  expect(statusText).not.toBe('NO_BANNER');
});
