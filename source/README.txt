TG VOICE SCANNER
================

1. ЛОКАЛЬНО получи SESSION_STRING:
   python save_session.py
   (введи номер и код, скопируй строку)

2. ЗАПОЛНИ .env файл (переименуй .env.example → .env)

3. ЕСЛИ BOTHOST НЕ ВИДИТ .env:
   - Создай файл session.txt в корне проекта
   - Вставь туда SESSION_STRING одной строкой
   - config.py подхватит его автоматически

4. ЗАПУСК:
   python admin_bot.py

BOTHOST:
- Загрузи все файлы (включая .env или session.txt)
- Добавь переменные из .env в панель (кроме SESSION_STRING — его лучше в session.txt)
- Подключи Volume к /app/data
- Deploy

ВАЖНО:
- TARGET_GROUP — супергруппа с темами (форум)
- Сканер — админ в TARGET_GROUP
- В SOURCE_GROUPS — обычный участник
