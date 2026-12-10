from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time
import requests

# --- НАСТРОЙКИ ---
OTK_URL = "https://lk.otk.su/login" 
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 
# ВСТАВЬ СВОЙ ВЕБХУК БИТРИКС24 (со слэшем на конце)
BITRIX_WEBHOOK = "https://b24-9ud4nn.bitrix24.ru/rest/14/4161wxds15wdkfmf/" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk_from_bitrix_chat(chat_name: str, driver_name: str, truck_plate: str, trailer_plate: str, test_mode: bool = False) -> str:
    """Ищет чат, забирает файлы и отправляет в ОТК. Защищен от багов API."""
    try:
        # 1. Ищем чат
        res = requests.post(f"{BITRIX_WEBHOOK}im.recent.get.json", json={"SKIP_OPENLINES": "Y"})
        result_data = res.json().get('result', [])
        
        # Проверяем, вернул ли Битрикс24 список или словарь
        if isinstance(result_data, dict):
            items = result_data.get('items', [])
        elif isinstance(result_data, list):
            items = result_data
        else:
            items = []

        target_chat_id = None
        for item in items:
            if isinstance(item, dict) and chat_name.lower() in item.get('title', '').lower():
                target_chat_id = item.get('id')
                break

        if not target_chat_id:
            return f"Ошибка: Чат '{chat_name}' не найден среди доступных вебхуку."

        # 2. Получаем сообщения
        res_msgs = requests.post(f"{BITRIX_WEBHOOK}im.dialog.messages.get.json", json={
            "DIALOG_ID": target_chat_id,
            "LIMIT": 50 
        })
        
        res_msgs_json = res_msgs.json()
        if 'error' in res_msgs_json:
            return f"Ошибка API сообщений: {res_msgs_json.get('error_description')}"
            
        result_data = res_msgs_json.get('result', {})
        
        # Безопасный парсинг сообщений
        if isinstance(result_data, dict):
            messages = result_data.get('messages', [])
        elif isinstance(result_data, list):
            messages = result_data
        else:
            messages = []

        downloaded_files = []
        file_count = 0

        # 3. Ищем и скачиваем файлы
        for msg in messages:
            if not isinstance(msg, dict):
                continue
                
            # А) Файлы в массиве files (если прикреплены напрямую)
            files = msg.get('files', [])
            if isinstance(files, list):
                for file in files:
                    if isinstance(file, dict):
                        file_url = file.get('urlDownload') or file.get('urlShow')
                        if file_url:
                            ext = ".jpg"
                            name = file.get('name', '').lower()
                            if name.endswith('.pdf'): ext = ".pdf"
                            elif name.endswith('.png'): ext = ".png"
                            
                            file_path = f"/tmp/doc_{file_count}{ext}"
                            try:
                                file_content = requests.get(file_url, timeout=15).content
                                with open(file_path, "wb") as f:
                                    f.write(file_content)
                                downloaded_files.append(file_path)
                                file_count += 1
                            except Exception:
                                pass

            # Б) Файлы в params.FILE_ID (если загружены через интерфейс чата)
            params = msg.get('params', {})
            if isinstance(params, dict):
                file_ids = params.get('FILE_ID', [])
                if isinstance(file_ids, (int, str)):
                    file_ids = [file_ids]
                elif not isinstance(file_ids, list):
                    file_ids = []
                    
                for f_id in file_ids:
                    res_file = requests.post(f"{BITRIX_WEBHOOK}disk.file.get.json", json={"id": f_id})
                    res_file_json = res_file.json()
                    
                    if 'error' not in res_file_json:
                        file_info = res_file_json.get('result')
                        if isinstance(file_info, dict):
                            file_url = file_info.get('DOWNLOAD_URL')
                            if file_url:
                                ext = ".pdf"
                                name = file_info.get('NAME', '').lower()
                                if name.endswith('.jpg') or name.endswith('.jpeg'): ext = ".jpg"
                                elif name.endswith('.png'): ext = ".png"
                                
                                file_path = f"/tmp/doc_{file_count}{ext}"
                                try:
                                    file_content = requests.get(file_url, timeout=15).content
                                    with open(file_path, "wb") as f:
                                        f.write(file_content)
                                    downloaded_files.append(file_path)
                                    file_count += 1
                                except Exception:
                                    pass

        if not downloaded_files:
            return f"Ошибка: В чате '{target_chat_id}' не найдено файлов. (Проверь, что файлы не удалены и вебхук имеет права на Диск)."

        if test_mode:
            return f"ТЕСТ УСПЕШЕН! Чат: {target_chat_id}. Скачано файлов: {len(downloaded_files)}. В ОТК не отправлял."

        # 4. Отправляем в ОТК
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
            time.sleep(4)

            page.click('button[type="submit"]:has-text("Создать")')
            try:
                page.wait_for_url(lambda url: "/create/" not in url, timeout=20000)
            except Exception:
                pass
            
            result_link = page.url 
            browser.close()
            
            if "/create/" in result_link:
                return f"Ошибка: форма в ОТК не отправилась."
            
            return f"УСПЕХ! Заявка создана. Ссылка: {result_link}"

    except Exception as e:
        return f"Критическая ошибка Python: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
