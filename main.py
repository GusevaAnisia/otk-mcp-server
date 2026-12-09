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
def send_to_otk(driver_name: str, truck_plate: str, trailer_plate: str, doc_paths: list[str]) -> str:
    """Отправляет данные на проверку в ОТК. Принимает ссылки на файлы (doc_paths)."""
    try:
        downloaded_files = []
        
        for i, url in enumerate(doc_paths):
            if not url:
                continue
            file_path = f"/tmp/doc_{i}.jpg"
            response = requests.get(url)
            if response.status_code == 200:
                with open(file_path, "wb") as f:
                    f.write(response.content)
                downloaded_files.append(file_path)
            else:
                return f"Ошибка скачивания файла: {url}"

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"]
            )
            page = browser.new_page()

            # Авторизация
            page.goto(OTK_URL)
            page.fill('input[name="identifier"]', OTK_USER)
            page.fill('input[name="password"]', OTK_PASS)
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            # Переход
            page.wait_for_selector('text="Водитель и ТС"', timeout=10000)
            page.click('text="Водитель и ТС"')
            page.wait_for_load_state("networkidle")

            # Заполнение
            page.fill('input[name="fill-driverFull"]', driver_name)
            page.fill('input[name="driverBirthday"]', '01.01.1990')
            page.fill('input[name="fill-driver1"]', '+79991234567')
            
            page.fill('input[name="fill-truckOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="truckPlate"]', truck_plate)
            
            page.check('input[name="hasTrailer"][value="with"]')
            page.fill('input[name="fill-trailerOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="trailerPlate"]', trailer_plate)

            # Загрузка файлов
            if downloaded_files:
                page.set_input_files('input[type="file"]', downloaded_files)

            # Отправка
            page.click('button[type="submit"]:has-text("Создать")')
            
            # Ждем смены URL (страница результата)
            try:
                page.wait_for_url(lambda url: "/create/" not in url, timeout=25000)
            except Exception:
                pass
            
            time.sleep(2)
            result_link = page.url 

            browser.close()
            
            if "/create/" in result_link:
                return f"Ошибка: форма не отправилась. Возможно, файлы не подошли."
            
            return f"Успешно отправлено! Ссылка на результат: {result_link}"

    except Exception as e:
        return f"Ошибка при отправке в ОТК: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
