from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time
import base64

# --- НАСТРОЙКИ ---
OTK_URL = "https://lk.otk.su/login" 
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk(driver_name: str, truck_plate: str, trailer_plate: str, files_b64: list[str]) -> str:
    """Отправляет данные в ОТК. Принимает файлы в формате Base64."""
    try:
        file_payloads = []
        
        # Декодируем Base64 в память (без сохранения на диск)
        for i, b64_str in enumerate(files_b64):
            if not b64_str:
                continue
            # На всякий случай убираем префикс data:image/jpeg;base64,
            if "," in b64_str:
                b64_str = b64_str.split(",")[1]
                
            file_bytes = base64.b64decode(b64_str)
            file_payloads.append({
                "name": f"doc_{i}.jpg",
                "mimeType": "image/jpeg",
                "buffer": file_bytes
            })

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"]
            )
            page = browser.new_page()

            # Авторизация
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

            # Загрузка файлов из памяти
            if file_payloads:
                page.set_input_files('input[type="file"]', file_payloads)
                time.sleep(3) # Пауза, чтобы ОТК успел проглотить файлы

            # Отправка
            page.click('button[type="submit"]:has-text("Создать")')
            
            try:
                page.wait_for_url(lambda url: "/create/" not in url, timeout=20000)
            except Exception:
                pass
            
            result_link = page.url 
            browser.close()
            
            if "/create/" in result_link:
                return f"Ошибка: форма не отправилась. Возможно, файлы не подошли (или превышен лимит веса)."
            
            return f"Успешно! Ссылка на результат: {result_link}"

    except Exception as e:
        return f"Ошибка: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
