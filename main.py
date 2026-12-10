from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time
import requests

# --- НАСТРОЙКИ ---
OTK_URL = "https://lk.otk.su/login" 
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 
# Твой вебхук Битрикс24 (обязательно со слэшем на конце)
BITRIX_WEBHOOK = "https://b24-9ud4nn.bitrix24.ru/rest/14/4161wxds15wdkfmf/" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk_from_bitrix_chat(chat_name: str, driver_name: str, truck_plate: str, trailer_plate: str, test_mode: bool = False) -> str:
    """Ищет чат по названию в Битрикс24, берет файлы и отправляет в ОТК."""
    try:
        # 1. Получаем список последних чатов
        res = requests.post(f"{BITRIX_WEBHOOK}im.recent.get.json", json={"SKIP_OPENLINES": "Y"})
        if res.status_code != 200:
            return f"Ошибка API Битрикс24 (recent): {res.text}"

        # ИСПРАВЛЕНИЕ: im.recent.get возвращает список в поле result, а не словарь
        result_data = res.json().get('result', [])
        if isinstance(result_data, dict):
            items = result_data.get('items', [])
        else:
            items = result_data

        if not items:
            return f"Ошибка: Битрикс24 вернул пустой список чатов. Проверь права вебхука (im)."
        
        # 2. Ищем чат по названию
        target_chat_id = None
        for item in items:
            title = item.get('title', '')
            if chat_name.lower() in title.lower() or "м02" in title.lower() or "m02" in title.lower():
                target_chat_id = item.get('id')
                break

        if not target_chat_id:
            # Выведем список найденных названий для отладки
            titles = [item.get('title', 'Без названия') for item in items]
            return f"Ошибка: Не удалось найти чат '{chat_name}'. Доступные чаты: {titles}"

        # 3. Получаем историю сообщений этого чата
        res_msgs = requests.post(f"{BITRIX_WEBHOOK}im.dialog.messages.get.json", json={
            "DIALOG_ID": target_chat_id,
            "LIMIT": 30 
        })
        
        messages = res_msgs.json().get('result', {}).get('messages', [])
        
        downloaded_files = []
        file_count = 0

        # 4. Вытаскиваем файлы
        for msg in messages:
            files = msg.get('files', [])
            for file in files:
                # В Битрикс24 ссылка может называться urlDownload или urlShow
                file_url = file.get('urlDownload') or file.get('urlShow')
                if file_url:
                    file_path = f"/tmp/doc_{file_count}.pdf"
                    file_content = requests.get(file_url).content
                    with open(file_path, "wb") as f:
                        f.write(file_content)
                    downloaded_files.append(file_path)
                    file_count += 1
        
        if not downloaded_files:
            return f"Ошибка: В чате '{target_chat_id}' не найдено файлов. Проверь, что файлы прикреплены к сообщениям."

        if test_mode:
            return f"ТЕСТ УСПЕШЕН. Чат найден (ID: {target_chat_id}). Скачано {len(downloaded_files)} файлов. В ОТК не отправлял."

        # 5. Отправляем в ОТК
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
                return f"Ошибка: форма в ОТК не отправилась."
            
            return f"Успешно! Ссылка на результат: {result_link}"

    except Exception as e:
        return f"Ошибка Python: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
