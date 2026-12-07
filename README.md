# CaptchaOCR

![Капчи Minecraft, отрендеренные Java-генераторами проекта: цифры, слова и карты в стиле плагинных антиботов](assets/hero.png)

![BotFilter/map](assets/sample-01.png)![CaptchaVerifyZ/map](assets/sample-02.png)![LimboFilter/map](assets/sample-03.png)![haq/mapcha/map](assets/sample-04.png)![GalleryCaptcha/ru-web](assets/sample-05.png)![sonar/complex](assets/sample-06.png)

*Рендеры генераторов проекта, не скриншоты игры.*

## Что это

Java-генераторы в `dataset/generator` и `dataset/generator_ru` умеют 46 типов капч
реальных плагинов-антиботов Minecraft и рендерят их вместе с разметкой (текст, ответ,
координаты строки).
На Hugging Face опубликовано 24 типа / 240 000 строк в 13 parquet —
https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset; остальное рендерится локально.
На этих данных дообучен узнаватель PP-OCRv6 — https://huggingface.co/Titlehhhh/captchaocr-ppocrv6.
`webapp/` — офлайн-демо и OpenAI-совместимый сервер поверх него.

## Структура

| Путь | Содержимое |
|---|---|
| `assets/` | иллюстрации этого README |
| `dataset/generator/` | генераторы капч англоязычных плагинов (Java 21) |
| `dataset/generator_ru/` | генераторы русскоязычных капч (Java 21) |
| `dataset/out*` | сгенерированные PNG + `labels.jsonl`; в git не хранятся, живут на диске и на HF |
| `train/` | своя CRNN+CTC, дообучение PP-OCRv6, экспорт на HF |
| `tools/` | чекеры разметки, скачивание датасета, публикация на HF, экспорт parquet |
| `webapp/` | офлайн-демо (`app.py`) и OpenAI-совместимый сервер (`openai_server.py`) |
| `build.ps1` | пересборка обоих датасетов из генераторов |

## Установка и запуск

Нужен Python 3.13+.

```powershell
python -m venv .venv-gpu
.venv-gpu\Scripts\python.exe -m pip install torch==2.14.1+cu126 --index-url https://download.pytorch.org/whl/cu126
.venv-gpu\Scripts\python.exe -m pip install -r requirements.txt

# демо на http://127.0.0.1:8765/
.venv-gpu\Scripts\python.exe webapp\app.py
```

Веса при первом запуске автоматически скачиваются с Hugging Face в `.hf-cache/`
репозитория; для ручной загрузки заранее — `hf download Titlehhhh/captchaocr-ppocrv6`.
Флаги: `--device`, `--checkpoint` (свой `.pt` вместо весов с HF), `--no-model`
(страница работает без модели).

Встроенные примеры берутся из локальных рендеров `dataset/out*`; на чистом клоне
их нет — загружайте свои картинки. Рендер:

```powershell
.\build.ps1    # нужен JDK 21; по 100 PNG на тип в dataset/out и dataset/out_ru
```

Второй способ — OpenAI-совместимый сервер: `POST /v1/chat/completions` с картинкой
в сообщении, порт 8000, `--model-id captchaocr-ppocrv6`, фоновый режим через
`"background": true`. Модель берёт так же, как демо: без локального `.pt` — веса
с HF, флаг `--checkpoint` подменяет их своим файлом.

## Пересборка датасета и обучение (необязательно)

```powershell
# полный датасет с HF в dataset/full
.venv-gpu\Scripts\python.exe tools\fetch_dataset.py

# своя CRNN+CTC на локальных рендерах (нужен GPU; флаги --epochs, --batch-size, --trees, --quick)
.venv-gpu\Scripts\python.exe train\train.py

# дообучение PP-OCRv6 (нужен GPU; флаги --epochs, --batch-size, --eval-only)
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py
```

## Модель

Публикация — https://huggingface.co/Titlehhhh/captchaocr-ppocrv6: PP-OCRv6
(medium rec), дообученная на сгенерированных капчах, 77 МБ.

Числа ниже — замер на закрытом наборе, у читателя его нет; скрипт замера —
в git-истории.
На вырезанных строках, 18 типах, которых не было в обучении: median exact 0.8875,
micro 0.7797, CER 0.0344.
Цепочка «кадр → найти строку → прочитать» на 840 кадрах того же набора:
66.79 % по разметке (потолок), 62.26 % с автоматическим кроппером, 43.57 %
по всему кадру. Узкое место — кроппер, не узнаватель.

![Цепочка: кадр, кроппер, узнаватель](assets/pipeline.png)

## Лицензия

Код репозитория — MIT (см. `LICENSE`). Опубликованные веса — Apache-2.0
(карточка модели на HF). Картинки датасета воспроизводят рендеринг сторонних
плагинов, поэтому у каждой строки лицензия её плагина-источника — см. карточку
датасета и поле `source` в `labels.jsonl`.
