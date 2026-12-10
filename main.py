from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time
import requests

# --- НАСТРОЙКИ ---
OTK_URL = "https://lk.otk.su/login" 
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk(driver_name: str, truck_plate: str, trailer_plate: str, doc_paths: list[str], test_mode: bool = False) -> str:
    """Отправляет данные в ОТК. Если test_mode=True, только проверяет файлы и возвращает их."""
    try:
        downloaded_files = []
        
        # 1. Скачиваем файлы по ссылкам
        for i, url in enumerate(doc_paths):
            if not url:
                continue
            file_path = f"/tmp/doc_{i}.jpg"
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            response = requests.get(url, headers=headers, timeout=20)
            
            if 'text/html' in response.headers.get('Content-Type', ''):
                return f"Ошибка: Ссылка {url} ведет на HTML-страницу, а не на картинку."
                
            with open(file_path, "wb") as f:
                f.write(response.content)
            downloaded_files.append(file_path)

        if not downloaded_files:
            return "Ошибка: Не удалось скачать файлы."

        # --- РЕЖИМ ПРОВЕРКИ ФАЙЛОВ ---
        if test_mode:
            verified_links = []
            for f_path in downloaded_files:
                with open(f_path, 'rb') as f:
                    # Загружаем скачанный файл обратно на хостинг, чтобы ты могла его открыть
                    res = requests.post(
                        "https://catbox.moe/user/api.php", 
                        data={"reqtype": "fileupload"}, 
                        files={"fileToUpload": f}
                    )
                    if res.status_code == 200:
                        verified_links.append(res.text)
            
            return f"ТЕСТ УСПЕШЕН. Робот скачал эти файлы и готов отправить их в ОТК. Открой ссылки, чтобы проверить качество:\n" + "\n".join(verified_links)

        # --- БОЕВОЙ РЕЖИМ (если test_mode=False) ---
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page()

            # Авторизация и переход
            page.goto(OTK_URL, wait_until="domcontentloaded")
            page.fill('input[name="identifier"]', OTK_USER)
            page.fill('input[name="password"]', OTK_PASS)
            page.click('button[type="submit"]')
            page.wait_for_selector('text="Водитель и ТС"', timeout=15000)
            page.click('text="Водитель и ТС"')
            page.wait_for_selector('input[name="fill-driverFull"]', timeout=15000)

            # Заполнение
            page.fill('input[name="fill-driverFull"]', driver_name)
            page.fill('input[name="driverBirthday"]', '01.01.1990')
            page.fill('input[name="fill-driver1"]', '+79991234567')
            page.fill('input[name="fill-truckOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="truckPlate"]', truck_plate)
            page.check('input[name="hasTrailer"][value="with"]')
            page.fill('input[name="fill-trailerOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="trailerPlate"]', trailer_plate)

            if downloaded_files:
                page.set_input_files('input[type="file"]', downloaded_files)
                time.sleep(3)

            page.click('button[type="submit"]:has-text("Создать")')
            try:
                page.wait_for_url(lambda url: "/create/" not in url, timeout=20000)
            except Exception:
                pass
            
            result_link = page.url 
            browser.close()
            
            if "/create/" in result_link:
                return f"Ошибка: форма не отправилась."
            
            return f"Успешно! Ссылка на результат: {result_link}"

    except Exception as e:
        return f"Ошибка: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
