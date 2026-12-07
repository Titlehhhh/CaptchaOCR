# CaptchaOCR

![Капчи Minecraft, отрендеренные Java-генераторами проекта: цифры, слова и карты в стиле плагинных антиботов](assets/hero.png)

![BotFilter/map](assets/sample-01.png)![CaptchaVerifyZ/map](assets/sample-02.png)![LimboFilter/map](assets/sample-03.png)![haq/mapcha/map](assets/sample-04.png)![GalleryCaptcha/ru-web](assets/sample-05.png)![sonar/complex](assets/sample-06.png)

*Рендеры генераторов проекта, не скриншоты игры.*

## Что это

Java-генераторы в `dataset/generator` и `dataset/generator_ru` описывают 46 типов капч
реальных плагинов-антиботов Minecraft и рендерят их вместе с разметкой (текст, ответ,
координаты строки). На диске отрендерено 25 типов × 10 000 = 250 000 PNG в `dataset/out*`;
на Hugging Face опубликовано 24 типа / 240 000 строк в 13 parquet:
https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset.
На этих данных дообучен узнаватель PP-OCRv6 (`universal_v1`):
https://huggingface.co/Titlehhhh/captchaocr-ppocrv6.
`webapp/` — офлайн-демо и OpenAI-совместимый сервер поверх него.

## Структура

| Путь | Содержимое |
|---|---|
| `assets/` | иллюстрации этого README |
| `dataset/generator/` | генераторы капч англоязычных плагинов (Java 21) |
| `dataset/generator_ru/` | генераторы русскоязычных капч (Java 21) |
| `dataset/out*` | сгенерированные PNG + `labels.jsonl`; в git не хранятся, только на диске и на HF |
| `train/` | своя CRNN+CTC, дообучение PP-OCRv6, экспорт на HF |
| `tools/` | чекеры разметки, скачивание датасета, публикация на HF, экспорт parquet |
| `webapp/` | офлайн-демо (`app.py`) и OpenAI-совместимый сервер (`openai_server.py`) |
| `build.ps1` | пересборка обоих датасетов из генераторов |

## Установка и запуск

Нужны JDK 21 и Python 3.13+.

```powershell
# 1) зависимости (сборка torch с CUDA ставится отдельно)
python -m venv .venv-gpu
.venv-gpu\Scripts\python.exe -m pip install torch==2.14.1+cu126 --index-url https://download.pytorch.org/whl/cu126
.venv-gpu\Scripts\python.exe -m pip install -r requirements.txt

# 2) пересобрать датасет — то, что делает build.ps1, с явным javac
javac -encoding UTF-8 -d build\classes -sourcepath dataset\generator (Get-ChildItem dataset\generator -Recurse -Filter *.java).FullName
java -Djava.awt.headless=true -cp build\classes dev.captcha.Gen dataset\out 100
java -Djava.awt.headless=true -cp build\classes dev.captcha.Validate dataset\out
javac -encoding UTF-8 -d build\classes_ru -sourcepath dataset\generator_ru (Get-ChildItem dataset\generator_ru -Recurse -Filter *.java).FullName
java -Djava.awt.headless=true -cp build\classes_ru dev.captcha.Gen dataset\out_ru 100
java -Djava.awt.headless=true -cp build\classes_ru dev.captcha.Validate dataset\out_ru

# 3) офлайн-демо на http://127.0.0.1:8765/ (флаги: --device, --checkpoint, --no-model)
.venv-gpu\Scripts\python.exe webapp\app.py

# 4) обучение CRNN+CTC (флаги: --epochs, --batch-size, --charset, --trees, --quick)
.venv-gpu\Scripts\python.exe train\train.py
```

Полный датасет с HF скачивается в `dataset/full` командой
`.venv-gpu\Scripts\python.exe tools\fetch_dataset.py`.

## Модель

Публикация — https://huggingface.co/Titlehhhh/captchaocr-ppocrv6: PP-OCRv6 (medium rec),
дообученная на сгенерированных капчах; имя `universal_v1`, 8 файлов, 77 119 734 Б.

Замер на вырезанных строках, 18 невиданных типов: median exact 0.8875,
micro 0.7797, CER 0.0344.

Цепочка «кадр → найти строку → прочитать» на 840 реальных кадрах:
66.79 % по разметке (потолок), 62.26 % с автоматическим кроппером,
43.57 % по всему кадру. Узкое место — кроппер, не узнаватель.

Собственная CRNN+CTC из `train/train.py`, обученная с нуля, на тех же невиданных
плагинах даёт 0.381 micro — дообученная PP-OCRv6 заметно сильнее.

![Цепочка: кадр, кроппер, узнаватель](assets/pipeline.png)

## Правила

- Не пушить в репозиторий без разрешения владельца.
- Не коммитить `dataset/out` и `dataset/out_ru`: датасет живёт на HF, в git — только код.
- Не публиковать `real_shots/` — скриншоты чужих плагинов остаются на диске.
- Измеренные числа не править руками: перемерять и обновлять вместе с прогоном.
- В Python-коде репозитория — ни комментариев, ни docstring'ов.

## Лицензия

Код репозитория — MIT (см. `LICENSE`). Опубликованные веса — Apache-2.0
(карточка модели на HF). Картинки датасета воспроизводят рендеринг сторонних
плагинов, поэтому у каждой строки лицензия её плагина-источника — см. карточку
датасета и поле `source` в `labels.jsonl`.
