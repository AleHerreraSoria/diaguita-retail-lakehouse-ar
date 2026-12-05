import asyncio
import random
from playwright.async_api import async_playwright

class BaseScrapper:
    def __init__(self):
        self.browser = None
        self.context = None
        self.playwright = None

    async def start_browser(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox"
            ]
        )
        self.context = await self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 768}
        )
        return await self.context.new_page()

    async def close_browser(self):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def scroll_page(self, page, scrolls=4, amount=800):
        """Fuerza el lazy loading bajando gradualmente."""
        for _ in range(scrolls):
            await page.mouse.wheel(0, amount)
            await asyncio.sleep(random.uniform(1.0, 2.0))