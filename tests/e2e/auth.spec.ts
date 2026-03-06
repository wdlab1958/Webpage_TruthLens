import { test, expect } from '@playwright/test';

test.describe('Authentication Flow', () => {
  test('should show login page for unauthenticated users', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveURL(/.*login/);
    await expect(page.locator('text=TruthLens')).toBeVisible();
    await expect(page.locator('text=Sign In')).toBeVisible();
  });

  test('should toggle between login and register', async ({ page }) => {
    await page.goto('/login');
    await expect(page.locator('text=Sign In')).toBeVisible();

    await page.click('text=Register');
    await expect(page.locator('input[placeholder="Name"]')).toBeVisible();

    await page.click('text=Sign In');
    await expect(page.locator('input[placeholder="Name"]')).not.toBeVisible();
  });

  test('should register a new user', async ({ page }) => {
    await page.goto('/login');
    await page.click('text=Register');

    await page.fill('input[placeholder="Name"]', 'Test User');
    await page.fill('input[placeholder="Email"]', `test${Date.now()}@truthlens.ai`);
    await page.fill('input[placeholder="Password"]', 'password123');
    await page.click('button[type="submit"]');

    // Should redirect to analyze page
    await expect(page).toHaveURL('/', { timeout: 10000 });
    await expect(page.locator('text=TruthLens')).toBeVisible();
  });

  test('should show error for invalid login', async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[placeholder="Email"]', 'nonexistent@test.com');
    await page.fill('input[placeholder="Password"]', 'wrongpass1');
    await page.click('button[type="submit"]');

    // Should show error toast
    await expect(page.locator('.react-hot-toast')).toBeVisible({ timeout: 5000 });
  });
});

test.describe('Authenticated Navigation', () => {
  test.beforeEach(async ({ page }) => {
    // Register and login
    await page.goto('/login');
    await page.click('text=Register');
    await page.fill('input[placeholder="Name"]', 'Nav Test');
    await page.fill('input[placeholder="Email"]', `nav${Date.now()}@truthlens.ai`);
    await page.fill('input[placeholder="Password"]', 'password123');
    await page.click('button[type="submit"]');
    await page.waitForURL('/');
  });

  test('should navigate to all sidebar pages', async ({ page }) => {
    // Analyze page (default)
    await expect(page.locator('h2:has-text("Analyze"), h2:has-text("분석")')).toBeVisible();

    // History
    await page.click('a[href="/history"]');
    await expect(page).toHaveURL('/history');

    // BI Dashboard
    await page.click('a[href="/bi"]');
    await expect(page).toHaveURL('/bi');

    // Settings
    await page.click('a[href="/settings"]');
    await expect(page).toHaveURL('/settings');

    // API Docs
    await page.click('a[href="/api-docs"]');
    await expect(page).toHaveURL('/api-docs');
  });

  test('should change language', async ({ page }) => {
    await page.click('a[href="/settings"]');
    await page.waitForURL('/settings');

    // Click English button
    await page.click('button:has-text("English")');
    await expect(page.locator('h2:has-text("Settings")')).toBeVisible();

    // Click Korean button
    await page.click('button:has-text("한국어")');
    await expect(page.locator('h2:has-text("설정")')).toBeVisible();
  });
});

test.describe('Analysis Flow (E2E)', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/login');
    await page.click('text=Register');
    await page.fill('input[placeholder="Name"]', 'E2E Test');
    await page.fill('input[placeholder="Email"]', `e2e${Date.now()}@truthlens.ai`);
    await page.fill('input[placeholder="Password"]', 'password123');
    await page.click('button[type="submit"]');
    await page.waitForURL('/');
  });

  test('should show analysis mode selector', async ({ page }) => {
    const modes = page.locator('button:has-text("Rapid"), button:has-text("Standard"), button:has-text("Precise"), button:has-text("신속"), button:has-text("표준"), button:has-text("정밀")');
    await expect(modes.first()).toBeVisible();
  });

  test('should show dropzone area', async ({ page }) => {
    const dropzone = page.locator('[class*="border-dashed"]');
    await expect(dropzone).toBeVisible();
  });

  test('should show URL input', async ({ page }) => {
    const urlInput = page.locator('input[type="url"]');
    await expect(urlInput).toBeVisible();
  });
});
