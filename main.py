from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time
import base64

OTK_URL = "https://lk.otk.su/login" 
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk(driver_name: str, truck_plate: str, trailer_plate: str, file_b64: str, test_mode: bool = False) -> str:
    """Принимает файл в Base64. Если test_mode=True, просто проверяет файл и не идет в ОТК."""
    try:
        if "," in file_b64:
            file_b64 = file_b64.split(",")[1]
            
        file_path = "/tmp/doc.jpg"
        file_data = base64.b64decode(file_b64)
        
        with open(file_path, "wb") as f:
            f.write(file_data)

        # --- РЕЖИМ ТЕСТИРОВАНИЯ (БЕЗ ОТК) ---
        if test_mode:
            file_size_kb = len(file_data) / 1024
            return f"ТЕСТ УСПЕШЕН. Сервер получил файл и сохранил его. Размер: {file_size_kb:.2f} КБ. В ОТК НЕ ОТПРАВЛЯЛ."

        # --- БОЕВОЙ РЕЖИМ (С ОТПРАВКОЙ В ОТК) ---
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page()

            page.goto(OTK_URL, wait_until="domcontentloaded")
            page.fill('input[name="identifier"]', OTK_USER)
            page.fill('input[name="password"]', OTK_PASS)
            page.click('button[type="submit"]')
            
            page.wait_for_selector('text="Водитель и ТС"', timeout=15000)
            page.click('text="Водитель и ТС"')
            page.wait_for_selector('input[name="fill-driverFull"]', timeout=15000)

            page.fill('input[name="fill-driverFull"]', driver_name)
            page.fill('input[name="driverBirthday"]', '01.01.1990')
            page.fill('input[name="fill-driver1"]', '+79991234567')
            page.fill('input[name="fill-truckOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="truckPlate"]', truck_plate)
            page.check('input[name="hasTrailer"][value="with"]')
            page.fill('input[name="fill-trailerOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="trailerPlate"]', trailer_plate)

            page.set_input_files('input[type="file"]', [file_path])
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
