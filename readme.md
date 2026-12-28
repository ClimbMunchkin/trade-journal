# 📓 Trade Journal

Веб-журнал для учёта и анализа торговых сделок: фиксация входов/выходов, тэги, скриншоты, статистика и кривая доходности.

![Python](https://img.shields.io/badge/Python-3.12-blue)
![Flask](https://img.shields.io/badge/Flask-3.0-green)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED)

> **Скриншоты:** надо добавить сюда 2–3 изображения — главная в светлой/тёмной теме, вкладка статистики, форма сделки с тэгами.

## ✨ Возможности

- **Сделки** — добавление, редактирование и удаление через модальное окно (AJAX).
- **Тэги** — справочник с категориями (`Strategy`, `Setup`, `Mistake`, `Exit Reason`, `Entry Model`, `Misc`), мультиселект в стиле TradingView.
- **Скриншоты** — загрузка из файла, drag & drop или вставка из буфера (`Ctrl+V`), просмотр в лайтбоксе.
- **Статистика** — отдельная вкладка с метриками (Win rate, P&L, Profit factor, Max drawdown) и Equity curve.
- **Темы оформления** — светлая и тёмная, переключение без перезагрузки, сохранение в `localStorage`.
- **Экспорт** — выгрузка сделок в CSV и генерация демо-данных.

## 🧱 Стек

- **Backend:** Python 3.12, Flask 3, psycopg2
- **БД:** PostgreSQL 16
- **Frontend:** Jinja2, Vanilla JS, Chart.js
- **Инфраструктура:** Docker, Docker Compose, Gunicorn

## 🚀 Быстрый старт

```bash
git clone https://github.com/ClimbMunchkin/trade-journal.git
cd trade-journal
docker compose up -d --build
```

Приложение: [http://localhost:5000](http://localhost:5000)

### Переменные окружения

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DB_HOST` | `localhost` (`db` в compose) | Хост PostgreSQL |
| `DB_PORT` | `5432` | Порт БД |
| `DB_NAME` | `trades` | Имя базы |
| `DB_USER` | `trader` | Пользователь |
| `DB_PASSWORD` | `trader` | Пароль |
| `SECRET_KEY` | `dev-secret` | Ключ сессий Flask |
| `UPLOAD_DIR` | `/app/uploads` | Каталог скриншотов |
| `MAX_CONTENT_LENGTH` | `5242880` | Лимит размера файла (5 МБ) |

## 🗂 Структура проекта

```text
.
├── app.py              # HTTP-маршруты Flask
├── journal.py          # Бизнес-логика: сделки, тэги, статистика
├── db.py               # Подключение к PostgreSQL и инициализация схемы
├── config.py           # Конфигурация из переменных окружения
├── templates/
│   └── index.html      # Единый шаблон приложения
├── static/
│   ├── theme.js        # Инициализация темы до отрисовки
│   └── app.js          # Клиентская логика (модалки, тэги, скриншоты, график)
├── uploads/            # Скриншоты сделок (volume)
├── Dockerfile
└── docker-compose.yml
```

## 🗺 Roadmap

Крупные планы; подробный список задач ведётся в [Issues](../../issues).

- [ ] **Счета:** выбор счёта, валюта, пополнения и движения средств
- [ ] **Жизненный цикл сделки:** раздельные open/close, частичные закрытия и усреднения
- [ ] **Поля сделки:** `Confidence`, многострочное описание, `Tick Size` / `Tick Value`
- [ ] **Аналитика:** фильтры и поиск, статистика в разрезе тэгов и счетов

## 🗃 Данные и резервные копии

- База данных хранится в Docker-томе `pgdata`.
- Скриншоты — в локальной папке `./uploads` (монтируется в контейнер).

