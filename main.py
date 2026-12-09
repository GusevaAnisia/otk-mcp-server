from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time

# --- НАСТРОЙКИ ---
OTK_URL = "https://lk.otk.su/login" # Реальный URL входа
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk(driver_name: str, truck_plate: str, trailer_plate: str, doc_paths: list[str]) -> str:
    """
    Отправляет данные водителя и ТС на проверку в ОТК.
    Возвращает ссылку на результат или сообщение об ошибке.
    """
    try:
        with sync_playwright() as p:
            # 1. Запускаем браузер (headless=True для работы без экрана)
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()

            # 2. Авторизация
            page.goto(OTK_URL)
            page.fill('input[name="identifier"]', OTK_USER)
            page.fill('input[name="password"]', OTK_PASS)
            page.click('button[type="submit"]')
            page.wait_for_load_state("networkidle")

            # 3. Переход на форму создания проверки
            # Ждем загрузки и кликаем по первой карточке "Перевозчик + Водитель + ТС (Рейс)"
            page.wait_for_selector('text="Перевозчик + Водитель + ТС (Рейс)"', timeout=10000)
            page.click('text="Перевозчик + Водитель + ТС (Рейс)"')
            page.wait_for_load_state("networkidle")

            # 4. Заполнение формы
            # Контакт
            page.fill('input[name="contactFullName"]', 'Тестовый Контакт')
            page.fill('input[name="contactPhone1"]', '+79991234567')
            page.fill('input[name="contactEmail"]', 'test@test.ru')
            
            # Контрагент
            page.fill('input[name="legalEntityTin"]', '7700000000')
            page.fill('input[name="legalEntityName"]', 'ООО Тест')
            
            # Водитель
            page.fill('input[name="fill-driverFull"]', driver_name)
            page.fill('input[name="driverBirthday"]', '01.01.1990')
            page.fill('input[name="fill-driver1"]', '+79991234567')
            
            # Тягач и Прицеп
            page.fill('input[name="fill-truckOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="truckPlate"]', truck_plate)
            
            # Переключатель "С прицепом"
            page.check('input[name="hasTrailer"][value="with"]')
            page.fill('input[name="fill-trailerOwnerFull"]', 'ИП Тестов')
            page.fill('input[name="trailerPlate"]', trailer_plate)

            # Рейс и груз (обязательные поля)
            page.fill('input[name="shipper"]', 'ООО Груз')
            page.fill('input[name="route"]', 'Москва - Питер')
            page.fill('input[name="cargoDescription"]', 'Мебель')
            page.fill('input#sumInsured', '100000') # Стоимость груза
            
            # 5. Загрузка файлов
            page.set_input_files('input[type="file"]', doc_paths)

            # 6. Отправка формы
            page.click('button[type="submit"]:has-text("Создать")')
            
            # 7. Ожидание результата
            page.wait_for_load_state("networkidle", timeout=60000)
            time.sleep(2) # Небольшая пауза, чтобы URL точно обновился
            
            # Получаем ссылку из текущего URL (скорее всего, сайт перекинет на страницу результата)
            result_link = page.url 

            browser.close()
            return f"Успешно отправлено! Ссылка на результат: {result_link}"

    except Exception as e:
        return f"Ошибка при отправке в ОТК: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)