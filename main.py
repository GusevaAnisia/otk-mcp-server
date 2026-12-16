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
# ВСТАВЬ СВОЙ ВЕБХУК БИТРИКС24 (со слэшем на конце)
BITRIX_WEBHOOK = "https://b24-9ud4nn.bitrix24.ru/rest/14/4161wxds15wdkfmf/"

# Поле сделки "Проверка ОТК" (type: string)
OTK_RESULT_FIELD = "UF_CRM_1793978800123"

mcp = FastMCP("OTK_M02")


def normalize(s) -> str:
    """Безопасная нормализация: принимает str, int, None."""
    if s is None:
        return ""
    return str(s).lower().replace("м", "m")


def log(msg: str):
    print(f"[OTK] {msg}", flush=True)


@mcp.tool()
def test_bitrix_write(
    deal_id: str,
    entity_type: str = "deal",
    test_text: str = "ТЕСТ ЗАПИСИ В ПОЛЕ ПРОВЕРКА ОТК",
) -> str:
    """Пишет тестовый текст в поле Проверка ОТК без отправки в ОТК."""
    try:
        method = "crm.lead.update" if entity_type == "lead" else "crm.deal.update"
        payload = {"id": str(deal_id), "fields": {OTK_RESULT_FIELD: test_text}}
        res = requests.post(f"{BITRIX_WEBHOOK}{method}.json", json=payload)
        log(f"test_bitrix_write: status={res.status_code}, body={res.text[:500]}")
        if res.status_code == 200 and "error" not in res.json():
            return f"✅ Тест записи: поле {OTK_RESULT_FIELD} обновлено в {entity_type} {deal_id}"
        return f"⚠️ Ошибка записи: {res.text}"
    except Exception as e:
        return f"Ошибка: {e}"


@mcp.tool()
def send_to_otk_from_bitrix_chat(
    driver_name: str,
    phone: str,
    truck_owner: str,
    truck_plate: str,
    trailer_owner: str,
    trailer_plate: str,
    deal_id: str,
    chat_name: str = "M02",
    filter_keyword: str = "",
    entity_type: str = "deal",
    responsible_name: str = "Логист Тестов Т.Т.",
    test_mode: bool = False,
) -> str:
    """Ищет чат, забирает файлы, отправляет в ОТК и пишет результат в поле."""
    try:
        log(
            f"start: chat_name={chat_name!r}, deal_id={deal_id!r}, "
            f"entity_type={entity_type!r}, filter_keyword={filter_keyword!r}, "
            f"test_mode={test_mode!r}"
        )

        # 1. Ищем чат
        res = requests.post(f"{BITRIX_WEBHOOK}im.recent.get.json", json={"SKIP_OPENLINES": "Y"})
        result_data = res.json().get("result", [])
        if isinstance(result_data, dict):
            items = result_data.get("items", [])
        elif isinstance(result_data, list):
            items = result_data
        else:
            items = []

        norm_chat = normalize(chat_name)
        target_chat_id = None
        for item in items:
            if not isinstance(item, dict):
                continue
            title = item.get("title", "")
            item_id = item.get("id", "")
            chat_id = item.get("chat_id", "")
            if any(normalize(c) == norm_chat for c in [title, item_id, chat_id]):
                target_chat_id = item_id
                break

        if not target_chat_id:
            titles = [
                f"{it.get('title')} (id={it.get('id')}, chat_id={it.get('chat_id')})"
                for it in items
                if isinstance(it, dict)
            ]
            log(f"chat not found, available={titles[:10]}")
            return f"Ошибка: Чат '{chat_name}' не найден. Доступные чаты: {titles[:10]}"

        log(f"target_chat_id={target_chat_id}")

        # 2. Получаем сообщения
        res_msgs = requests.post(
            f"{BITRIX_WEBHOOK}im.dialog.messages.get.json",
            json={"DIALOG_ID": target_chat_id, "LIMIT": 100},
        )
        result_data = res_msgs.json().get("result", {})
        if isinstance(result_data, dict):
            messages = result_data.get("messages", [])
        elif isinstance(result_data, list):
            messages = result_data
        else:
            messages = []

        def msg_id(m):
            try:
                return int(m.get("id", 0))
            except Exception:
                return 0

        messages_sorted = sorted(messages, key=msg_id, reverse=True)

        # 3. Выбираем сообщения-кандидаты
        candidates = []
        if filter_keyword:
            fk = normalize(filter_keyword)
            candidates = [m for m in messages_sorted if fk in normalize(m.get("text"))]
        else:
            for m in messages_sorted:
                has_files = bool(m.get("files")) or bool((m.get("params") or {}).get("FILE_ID"))
                if has_files:
                    candidates = [m]
                    break

        log(f"messages={len(messages_sorted)}, candidates={len(candidates)}")

        if not candidates:
            if filter_keyword:
                return f"Ошибка: не найдено сообщений с текстом '{filter_keyword}' и файлами в чате '{target_chat_id}'."
            return f"Ошибка: в чате '{target_chat_id}' не найдено сообщений с файлами."

        # 4. Скачиваем файлы
        downloaded_files = []
        file_count = 0

        for msg in candidates:
            files = msg.get("files", [])
            if isinstance(files, list):
                for file in files:
                    if not isinstance(file, dict):
                        continue
                    file_url = file.get("urlDownload") or file.get("urlShow")
                    if not file_url and file.get("id"):
                        res_file = requests.post(
                            f"{BITRIX_WEBHOOK}disk.file.get.json", json={"id": file.get("id")}
                        )
                        if "error" not in res_file.json() and isinstance(
                            res_file.json().get("result"), dict
                        ):
                            file_url = res_file.json()["result"].get("DOWNLOAD_URL")
                    if file_url:
                        ext = ".pdf" if (file.get("name") or "").lower().endswith(".pdf") else ".jpg"
                        file_path = f"/tmp/doc_{file_count}{ext}"
                        with open(file_path, "wb") as f:
                            f.write(requests.get(file_url, timeout=15).content)
                        downloaded_files.append(file_path)
                        file_count += 1

            params = msg.get("params", {})
            if isinstance(params, dict):
                file_ids = params.get("FILE_ID", [])
                if isinstance(file_ids, (int, str)):
                    file_ids = [file_ids]
                elif not isinstance(file_ids, list):
                    file_ids = []
                for f_id in file_ids:
                    res_file = requests.post(
                        f"{BITRIX_WEBHOOK}disk.file.get.json", json={"id": f_id}
                    )
                    if "error" not in res_file.json() and isinstance(
                        res_file.json().get("result"), dict
                    ):
                        file_url = res_file.json()["result"].get("DOWNLOAD_URL")
                        if file_url:
                            ext = ".pdf" if (res_file.json()["result"].get("NAME") or "").lower().endswith(".pdf") else ".jpg"
                            file_path = f"/tmp/doc_{file_count}{ext}"
                            with open(file_path, "wb") as f:
                                f.write(requests.get(file_url, timeout=15).content)
                            downloaded_files.append(file_path)
                            file_count += 1

        log(f"downloaded_files={len(downloaded_files)}")

        if not downloaded_files:
            return f"Ошибка: в чате '{target_chat_id}' не найдено файлов."

        if test_mode:
            return f"ТЕСТ УСПЕШЕН! Чат: {target_chat_id}. Скачано файлов: {len(downloaded_files)}."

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
            page.fill('input[name="driverBirthday"]', "01.01.1990")
            page.fill('input[name="fill-driver1"]', phone)
            page.fill('input[name="fill-truckOwnerFull"]', truck_owner)
            page.fill('input[name="truckPlate"]', truck_plate)

            page.check('input[name="hasTrailer"][value="with"]')
            page.fill('input[name="fill-trailerOwnerFull"]', trailer_owner)
            page.fill('input[name="trailerPlate"]', trailer_plate)

            page.set_input_files('input[type="file"]', downloaded_files)
            time.sleep(2)

            page.click('button[type="submit"]:has-text("Создать")')
            try:
                page.wait_for_url(lambda url: "/create/" not in url, timeout=15000)
            except Exception:
                pass
            result_link = page.url
            browser.close()

            url_changed = "/create/" not in result_link
            status_note = "" if url_changed else " (URL не изменился — проверь ОТК вручную)"
            log(f"result_link={result_link!r}, url_changed={url_changed}")

            # 6. Формируем текст и пишем в Битрикс24
            date_str = datetime.now().strftime("%d.%m.%Y %H:%M")
            comment_text = (
                f"Дата: {date_str}\n"
                f"Статус: Отправлен на проверку{status_note}\n"
                f"Состав: {driver_name} (Тягач: {truck_plate}, Прицеп: {trailer_plate})\n"
                f"Ответственный: {responsible_name}\n"
                f"Ссылка на результат: {result_link}"
            )

            update_status = "⚠️ Не удалось записать (не передан ID)."
            if deal_id:
                method = "crm.lead.update" if entity_type == "lead" else "crm.deal.update"
                payload = {"id": str(deal_id), "fields": {OTK_RESULT_FIELD: comment_text}}
                res_update = requests.post(f"{BITRIX_WEBHOOK}{method}.json", json=payload)
                log(f"bitrix status={res_update.status_code}, body={res_update.text[:500]}")
                if res_update.status_code == 200 and "error" not in res_update.json():
                    update_status = f"✅ Записано в {entity_type} {deal_id}{status_note}"
                else:
                    update_status = f"⚠️ Ошибка записи в Bitrix24: {res_update.text}"

            return f"УСПЕХ! Заявка в ОТК создана.\nСсылка: {result_link}\n{update_status}"

    except Exception as e:
        log(f"EXCEPTION: {e}")
        return f"Критическая ошибка Python: {str(e)}"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    mcp.run(transport="streamable-http", host="0.0.0.0", port=port)
