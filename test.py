from __future__ import annotations
from apify import Actor
from crawlee.playwright_crawler import PlaywrightCrawler, PlaywrightCrawlingContext
from playwright.async_api import Page

async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        # Lấy URL từ input, nếu không có thì dùng link mẫu (thay bằng link Threads bài viết cần lấy)
        start_urls = [
            url.get('url')
            for url in actor_input.get(
                'start_urls',
                [{'url': 'https://www.threads.net/@zuck/post/C_123456789'}], # Link ví dụ
            )
        ]

        if not start_urls:
            Actor.log.info('No start URLs specified, exiting...')
            await Actor.exit()

        # Dùng PlaywrightCrawler thay vì BeautifulSoupCrawler
        crawler = PlaywrightCrawler(
            max_requests_per_crawl=10,
            headless=True, # Chạy ẩn danh
            browser_type='chromium',
        )

        @crawler.router.default_handler
        async def request_handler(context: PlaywrightCrawlingContext) -> None:
            page: Page = context.page
            url = context.request.url
            Actor.log.info(f'Đang xử lý: {url}')

            # 1. Chờ trang load nội dung (Threads khá nặng)
            try:
                # Chờ element chứa bài viết xuất hiện (class này có thể đổi theo thời gian)
                # Mẹo: Tìm div có role="main" hoặc chứa nội dung bài viết
                await page.wait_for_selector('div[data-pressable-container="true"]', timeout=15000)
            except Exception:
                Actor.log.warning("Không load được nội dung hoặc bị chặn.")
                return

            # 2. Cuộn trang để load comment
            Actor.log.info('Đang cuộn trang để tải comments...')
            for _ in range(5): # Cuộn 5 lần
                await page.mouse.wheel(0, 3000)
                await page.wait_for_timeout(2000) # Chờ 2s để load

            # 3. Lấy dữ liệu
            # Lưu ý: Class của Threads bị mã hóa (vd: css-175oi2r). 
            # Cách tốt nhất là lấy text từ các div trông giống comment.
            
            # Lấy tất cả các khối text hiển thị trên màn hình
            elements = await page.locator('div[data-pressable-container="true"]').all()
            
            extracted_data = []
            for el in elements:
                text = await el.inner_text()
                if text and len(text) > 20: # Lọc bỏ các text rác quá ngắn
                    extracted_data.append({
                        'content': text.replace('\n', ' '),
                        'source_url': url
                    })

            Actor.log.info(f'Tìm thấy {len(extracted_data)} đoạn text (có thể là comment).')

            # Lưu dữ liệu
            await context.push_data(extracted_data)

        await crawler.run(start_urls)