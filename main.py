from fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import os
import time
import requests
from datetime import datetime

# --- НАСТРОЙКИ ---
OTK_URL = "https://lk.otk.su/login" 
OTK_USER = "replitovnareplita@gmail.com" 
OTK_PASS = "aspsber26" 
BITRIX_WEBHOOK = "https://b24-9ud4nn.bitrix24.ru/rest/14/твой_код_вебхука/" 

OTK_RESULT_FIELD = "COMMENTS" 

mcp = FastMCP("OTK_M02")

@mcp.tool()
def send_to_otk_from_bitrix_chat(
    chat_name: str, driver_name: str, phone: str, truck_owner: str,
    truck_plate: str, trailer_owner: str, trailer_plate: str, 
    deal_id: str, 
    filter_keyword: str = "", # НОВЫЙ ПАРАМЕТР: ищем файлы только в нужном сообщении
    entity_type: str = "deal", 
    responsible_name: str = "Логист Тестов Т.Т.",
    test_mode: bool = False
) -> str:
    """Ищет чат, забирает файлы по ключевому слову, отправляет в ОТК."""
    try:
        # 1. Ищем чат
        res = requests.post(f"{BITRIX_WEBHOOK}im.recent.get.json", json={"SKIP_OPENLINES": "Y"})
        result_data = res.json().get('result', [])
        items = result_data.get('items', []) if isinstance(result_data, dict) else result_data if isinstance(result_data, list) else []

        target_chat_id = None
        for item in items:
            if isinstance(item, dict) and chat_name.lower() in item.get('title', '').lower():
                target_chat_id = item.get('id')
                break

        if not target_chat_id:
            return f"Ошибка: Чат '{chat_name}' не найден."

        # 2. Скачиваем файлы (с фильтрацией)
        res_msgs = requests.post(f"{BITRIX_WEBHOOK}im.dialog.messages.get.json", json={"DIALOG_ID": target_chat_id, "LIMIT": 100})
        result_data = res_msgs.json().get('result', {})
        messages = result_data.get('messages', []) if isinstance(result_data, dict) else result_data if isinstance(result_data, list) else []

        downloaded_files = []
        file_count = 0
        found_messages = 0

        for msg in messages:
            if not isinstance(msg, dict): continue
            
            # --- НОВАЯ ЛОГИКА ФИЛЬТРАЦИИ ---
            msg_text = msg.get('text', '').lower()
            if filter_keyword and filter_keyword.lower() not in msg_text:
                continue # Пропускаем сообщение, если в нем нет ключевого слова
            # --------------------------------
            
            found_messages += 1

            files = msg.get('files', [])
            if isinstance(files, list):
                for file in files:
                    if isinstance(file, dict) and (file.get('urlDownload') or file.get('urlShow')):
                        ext = ".pdf" if file.get('name', '').lower().endswith('.pdf') else ".jpg"
                        file_path = f"/tmp/doc_{file_count}{ext}"
                        with open(file_path, "wb") as f: f.write(requests.get(file.get('urlDownload') or file.get('urlShow'), timeout=15).content)
                        downloaded_files.append(file_path); file_count += 1
                        
            params = msg.get('params', {})
            if isinstance(params, dict):
                file_ids = params.get('FILE_ID', [])
                if isinstance(file_ids, (int, str)): file_ids = [file_ids]
                for f_id in file_ids:
                    res_file = requests.post(f"{BITRIX_WEBHOOK}disk.file.get.json", json={"id": f_id})
                    if 'error' not in res_file.json() and isinstance(res_file.json().get('result'), dict):
                        file_url = res_file.json()['result'].get('DOWNLOAD_URL')
                        if file_url:
                            ext = ".pdf" if res_file.json()['result'].get('NAME', '').lower().endswith('.pdf') else ".jpg"
                            file_path = f"/tmp/doc_{file_count}{ext}"
                            with open(file_path, "wb") as f: f.write(requests.get(file_url, timeout=15).content)
                            downloaded_files.append(file_path); file_count += 1

        if not downloaded_files:
            return f"Ошибка: Не найдено файлов. Проверь, есть ли сообщение с текстом '{filter_keyword}' и прикрепленными к нему файлами."

        if test_mode:
            return f"ТЕСТ УСПЕШЕН! Найдено сообщений: {found_messages}. Скачано файлов: {len(downloaded_files)}."

        # 3. Отправляем в ОТК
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
            page.fill('input[name="fill-driver1"]', phone)
            page.fill('input[name="fill-truckOwnerFull"]', truck_owner)
            page.fill('input[name="truckPlate"]', truck_plate)
            
            page.check('input[name="hasTrailer"][value="with"]')
            page.fill('input[name="fill-trailerOwnerFull"]', trailer_owner)
            page.fill('input[name="trailerPlate"]', trailer_plate)
            
            page.set_input_files('input[type="file"]', downloaded_files)
            time.sleep(4)
            
            page.click('button[type="submit"]:has-text("Создать")')
            try: page.wait_for_url(lambda url: "/create/" not in url, timeout=20000)
            except Exception: pass
            result_link = page.url 
            browser.close()
            
            if "/create/" in result_link:
                return f"Ошибка: форма в ОТК не отправилась."
            
            # 4. Формируем текст
            date_str = datetime.now().strftime("%d.%m.%Y %H:%M")
            comment_text = (
                f"<b>Дата:</b> {date_str}<br>"
                f"<b>Статус:</b> Отправлен на проверку<br>"
                f"<b>Состав:</b> {driver_name} (Тягач: {truck_plate}, Прицеп: {trailer_plate})<br>"
                f"<b>Ответственный:</b> {responsible_name}<br>"
                f"<b>Ссылка на результат:</b> <a href='{result_link}'>{result_link}</a>"
            )

            # 5. Записываем в Битрикс24
            update_status = "⚠️ Не удалось записать (не передан ID)."
            if deal_id:
                method = "crm.lead.update" if entity_type == "lead" else "crm.deal.update"
                payload = {"id": deal_id, "fields": { OTK_RESULT_FIELD: comment_text }}
                res_update = requests.post(f"{BITRIX_WEBHOOK}{method}.json", json=payload)
                
                if res_update.status_code == 200 and 'error' not in res_update.json():
                    update_status = f"✅ Результат успешно записан в {entity_type} {deal_id}!"
                else:
                    update_status = f"⚠️ Ошибка записи в Битрикс24: {res_update.text}"

            return f"УСПЕХ! Заявка в ОТК создана.\nСсылка: {result_link}\n{update_status}"

    except Exception as e:
        return f"Критическая ошибка Python: {str(e)}"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
