# FNSAdapter

[![CI](https://github.com/andreykochegura/fnsadapter/actions/workflows/CI.yml/badge.svg)](https://github.com/andreykochegura/fnsadapter/actions/workflows/CI.yml)
[![Coverage](https://codecov.io/gh/andreykochegura/fnsadapter/branch/master/graph/badge.svg)](https://codecov.io/gh/andreykochegura/fnsadapter)
![With AI](https://img.shields.io/badge/With-AI-red?style=flat)

REST API-адаптер для асинхронной привязки самозанятого к партнёру через SOAP.

Тестовое на позицию python-разработчика.

## Требования

- Docker
- Python 3.13+
- SOAP endpoint, заданный через `SOAP_URL`.

**Безопасность:** проект не содержит запуска или проверки SOAP-эмулятора.
Все проверки проекта выполняются локально; сетевые вызовы SOAP происходят
только при наличии задач в очереди и заданного `SOAP_URL`.

## Запуск

1. Скопируйте `.env` и задайте уникальные пароли для `DATABASE_ADMIN_PASSWORD`, `DATABASE_APP_PASSWORD` и `DATABASE_MIGRATE_PASSWORD`.
2. Укажите адрес разрешённого SOAP endpoint в `SOAP_URL`.
3. Запустите сервис:

   ```bash
   docker compose up --build -d
   ```

4. Документация доступна по адресу `http://localhost:8000/docs` (если `IS_PRODUCTION=false`).

Сервисы запускаются в порядке: Firebird → bootstrap → миграции → API. Очередь обрабатывается фоновым asyncio worker внутри API-процесса. Для нескольких реплик требуется вынести worker в отдельный процесс и обеспечить общий распределённый limiter; текущая конфигурация рассчитана на один worker.

## API

### `POST /api/users/bind`

```json
{
  "full_name": "Иванов Иван Иванович",
  "inn": "123456789012",
  "phone": "+79990000001",
  "permissions": ["INCOME_LIST", "TAX_PAYMENT"]
}
```

Возвращает `202 Accepted`; адрес ресурса передаётся в заголовке `Location`. Повторная регистрация того же ИНН возвращает `409`.

### `GET /api/users/{inn}`

Возвращает ИНН, ФИО, телефон, статус (`PENDING`, `IN_PROGRESS`, `COMPLETED`, `FAILED`) и текущие права. `404` — пользователь не найден.

## Архитектура

- `api` — HTTP-контракт и валидация.
- `domain` — сущности, статусы и типы задач.
- `database/firebird` — Firebird repository, bootstrap и SQL-миграции.
- `engine` — очередь, lease задач, retry с exponential backoff и polling.
- `soap` — формирование XML, безопасный XML parsing и HTTP-клиент.

Каждый исходящий XML фиксируется до сетевого вызова. Ответ фиксируется целиком; сетевые ошибки записываются как входящая audit-запись с пустым payload и `error_text`. Записи аудита содержат корреляционный идентификатор.

Ограничение polling: общий интервал задаётся `GLOBAL_INTERVAL`; статус одной заявки опрашивается не чаще чем раз в 12 минут (с небольшим запасом относительно 5 запросов/час). Очередь хранится в Firebird. В текущем минимальном варианте глобальный limiter находится в памяти одного worker и поэтому не предназначен для нескольких параллельных API-реплик.

## История SOAP по пользователю

```sql
SELECT a.created_at, a.direction, a.method_name, a.related_message_id,
       a.http_status, a.soap_status, a.error_text, a.payload
FROM integration_audit_log a
JOIN users u ON u.id = a.related_user_id
WHERE u.requested_inn = '123456789012'
   OR u.fns_inn = '123456789012'
ORDER BY a.created_at, a.id;
```

## Локальные команды и проверки

| Команда                                                                         | Действие                          |
| ------------------------------------------------------------------------------- | --------------------------------- |
| `uv sync --all-groups`                                                          | Установка всех зависимостей       |
| `uv run ruff check src`                                                         | Проверка кода                     |
| `uv run ruff check --fix src`                                                   | Автоматическое исправление ошибок |
| `uv run ruff format src`                                                        | Форматирование                    |
| `uv run ruff format --check src`                                                | Проверка форматирования           |
| `uv run mypy src`                                                               | Статическая проверка типов        |
| `uv run lint-imports`                                                           | Проверка архитектуры импортов     |
| `uv run import-linter explore fnsadapter`                                       | Посмотреть зависимости            |
| `uv run pytest -v`                                                              | Запуск тестов                     |
| `uv run pytest -v --cov=fnsadapter --cov-report=term-missing --cov-report=html` | Тесты с проверкой покрытия        |

Тесты используют моки HTTP-клиента и никогда не обращаются к внешнему SOAP-сервису.
