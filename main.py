from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time

# --- НАСТРОЙКИ ---
OTK_URL = "https://lk.otk.su/login" 
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk(driver_name: str, truck_plate: str, trailer_plate: str, doc_paths: list[str]) -> str:
    """Отправляет данные на проверку в ОТК (тип: Водитель и ТС)."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()

            # 1. Авторизация
            page.goto(OTK_URL)
            page.fill('input[name="identifier"]', OTK_USER)
            page.fill('input[name="password"]', OTK_PASS)
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            # 2. Переход на форму "Водитель и ТС" (вместо "Перевозчик + Водитель...")
            page.wait_for_selector('text="Водитель и ТС"', timeout=10000)
            page.click('text="Водитель и ТС"')
            page.wait_for_load_state("networkidle")

            # 3. Заполнение оставшихся полей (только Водитель, Тягач, Прицеп)
            
            # Водитель
            page.fill('input[name="fill-driverFull"]', driver_name)
            page.fill('input[name="driverBirthday"]', '01.01.1990') # Тестовая дата
            page.fill('input[name="fill-driver1"]', '+79991234567') # Тестовый телефон
            
            # Тягач
            page.fill('input[name="fill-truckOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="truckPlate"]', truck_plate)
            
            # Прицеп (включаем переключатель и заполняем)
            page.check('input[name="hasTrailer"][value="with"]')
            page.fill('input[name="fill-trailerOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="trailerPlate"]', trailer_plate)

            # 4. Загрузка файлов (если пути переданы)
            if doc_paths:
                page.set_input_files('input[type="file"]', doc_paths)

            # 5. Отправка формы
            page.click('button[type="submit"]:has-text("Создать")')
            
            # 6. Ожидание результата
            page.wait_for_load_state("networkidle", timeout=60000)
            time.sleep(2)
            result_link = page.url 

            browser.close()
            return f"Успешно отправлено! Ссылка на результат: {result_link}"

    except Exception as e:
        return f"Ошибка при отправке в ОТК: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
