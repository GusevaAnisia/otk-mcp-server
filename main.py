from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time
import requests

# --- НАСТРОЙКИ ---
OTK_URL = "https://lk.otk.su/login" 
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 
# Твой вебхук Битрикс24
BITRIX_WEBHOOK = "https://b24-9ud4nn.bitrix24.ru/rest/14/твой_код_вебхука/" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk_from_bitrix_chat(chat_id: str, driver_name: str, truck_plate: str, trailer_plate: str, test_mode: bool = False) -> str:
    """Берет файлы из чата Битрикс24 и отправляет в ОТК."""
    try:
        # 1. Получаем последние сообщения из чата Битрикс24
        # Метод im.dialog.messages.get возвращает историю сообщений
        response = requests.post(f"{BITRIX_WEBHOOK}im.dialog.messages.get.json", json={
            "DIALOG_ID": chat_id,
            "LIMIT": 10 # Берем последние 10 сообщений
        })
        
        if response.status_code != 200:
            return f"Ошибка API Битрикс24: {response.text}"

        messages_data = response.json().get('result', {}).get('messages', [])
        
        downloaded_files = []
        file_count = 0

        # 2. Ищем файлы в сообщениях
        for msg in messages_data:
            # В Битрикс24 файлы могут лежать в 'files' или 'params'
            files = msg.get('files', [])
            for file in files:
                file_url = file.get('urlDownload')
                if file_url:
                    file_path = f"/tmp/doc_{file_count}.pdf" # Сохраняем как pdf или jpg
                    file_content = requests.get(file_url).content
                    with open(file_path, "wb") as f:
                        f.write(file_content)
                    downloaded_files.append(file_path)
                    file_count += 1
        
        if not downloaded_files:
            return "Ошибка: В указанном чате не найдено файлов."

        if test_mode:
            return f"ТЕСТ УСПЕШЕН. Скачано {len(downloaded_files)} файлов из чата {chat_id}. В ОТК не отправлял."

        # 3. Запускаем робота в ОТК (Playwright)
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

            # Загружаем все найденные файлы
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
