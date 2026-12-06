# ONBOARDING — что делать, если вы открыли этот репозиторий

Маршрут для человека или для нового агента. Найдите свою цель и идите по ней; всё остальное
можно дочитать потом. **Числа в этом файле — текущие на 06.12.2026** (в дереве генераторов 46 типов,
на диске 25 × 10 000 = 250 000 PNG, на HF опубликовано 24 типа / 240 000 строк; модель
опубликована с весами `universal_v1`). Если документация расходится с измерениями — **правы
измерения** (см. `reports/`).

## Коротко: что это за проект

**CaptchaOCR** — лаборатория моделей для решения Minecraft-капч. Две половины:

| половина | что это | где |
|---|---|---|
| **Датасет** | Java 21-генераторы, которые заново отрисовывают капчи 23 открытых Minecraft-плагинов-антиботов — 46 типов в дереве, **25 отрендерено на диске (250 000 PNG)**, 24 опубликовано на HF | `dataset/generator/`, `dataset/generator_ru/` → `dataset/out/`, `dataset/out_ru/` |
| **Модели** | харнессы для чужих OCR-моделей, свой CRNN+CTC с нуля и дообучение PP-OCRv6 с интерполяцией весов | `bench/`, `train/` |

Опубликовано на Hugging Face: **датасет** <https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset>
и **модель с весами** <https://huggingface.co/Titlehhhh/captchaocr-ppocrv6>.

## Типичные цели

| Я хочу | Что делать | Подробности |
|---|---|---|
| **Посмотреть капчи** | открыть витрину в браузере | [`dataset/samples/index.html`](../dataset/samples/index.html) — по 5 картинок на каждый из 46 типов, с золотыми ответами и поиском. Ничего устанавливать не надо. Витрина — выдержка прежнего рендера (46 типов, 22.10.2026) и с текущими 25 типами совпадает не полностью; полный набор — на Hugging Face |
| **Скачать датасет** | одна команда | `snapshot_download('Titlehhhh/captchaocr-dataset', repo_type='dataset')` — текущая parquet-версия, 240 000 строк. Старый `python tools\fetch_dataset.py` рассчитан на раскладку 46 × 500 PNG. Подробности — [`docs/DATASET.md`](DATASET.md) |
| **Обучить модель** | runbook + отдельная среда | [`docs/HOW_TO_TRAIN.md`](HOW_TO_TRAIN.md) — полный маршрут: обучение → остановка → продолжение → оценка → интерполяция → экспорт → публикация. Флаги тренажёра CRNN — [`train/README.md`](../train/README.md) |
| **Добавить свой тип капчи** | один Java-файл | `dataset/generator/dev/captcha/gens/<Имя>.java` — класс с публичным конструктором без аргументов, реализующий `dev.captcha.Cg`. Реестр править не надо: `dev.captcha.Gen` находит классы рефлексией. House rules — [`dataset/generator/AGENTS.md`](../dataset/generator/AGENTS.md) |
| **Увеличить датасет** | одна команда + 3 правила | [«Увеличить датасет»](#увеличить-датасет) — параллельный рендер `--jobs 36`, проверки, перезаливка на Hugging Face |

## Что здесь вообще есть

| | |
|---|---|
| `dataset/generator/`, `dataset/generator_ru/` | генераторы на Java 21: 46 типов капчи от 23 плагинов |
| `dataset/out/`, `dataset/out_ru/` | сгенерированный датасет: **25 типов × 10 000 PNG** + `labels.jsonl` (по 10 000 строк на тип) |
| `dataset/out_ru/*/real_shots/` | **517** эталонных скриншотов чужих плагинов — только на диске, **не публикуются** |
| `dataset/samples/` | витрина: 230 PNG + `dataset/samples/index.html` (выдержка из текущего рендера) |
| `train/` | своя модель CRNN+CTC, тренажёр, дообучение PP-OCRv6, интерполяция весов, экспорт в HF |
| `bench/` | харнессы для чужих OCR-моделей, единый протокол `bench/bench_models.py` |
| `tools/` | чекеры меток и полос, скрипт скачивания датасета, загрузка и проверка публикаций на HF |
| `webapp/` | локальная браузерная демка (порт 8765, офлайн, без зависимостей) |
| `reports/` | измеренные результаты: индекс — [`reports/README.md`](../reports/README.md), отчёт — [`reports/HTML/index.html`](../reports/HTML/index.html), старое — `reports/archive/` |
| `docs/` | эта документация |

## Окружение этой машины

| что | где | примечание |
|---|---|---|
| Java 21 | нужен **JDK 21** — поставьте его отдельно и задайте `JAVA_HOME` (например `$env:JAVA_HOME = "C:\Program Files\Java\jdk-21"`); путь в документации проекта не фиксирован | **`java`/`javac` НЕ на `PATH`** — зовите `"$env:JAVA_HOME\bin\javac.exe"` |
| Python с GPU | `.venv-gpu\Scripts\python.exe` (`torch 2.14.1+cu126`) | системный `python` — **CPU-only**, обучать на нём нельзя |
| GPU | GTX 1080 Ti, 11.8 ГБ | VLM-модели сюда не помещаются |
| Hugging Face | токен в `.hf-cache\token` (`$env:HF_HOME` = путь к `.hf-cache`), снапшоты моделей — в `.hf-cache\hub` (`$env:HF_HUB_CACHE` = путь к `.hf-cache\hub`) | токен не печатать и не коммитить |
| PowerShell | только Windows PowerShell 5.1, бинаря `pwsh` нет | выполнение `.ps1` заблокировано → **`build.ps1` запустить нельзя** |

Полная таблица путей и слоёв окружения — [`docs/LOCAL_ENV.md`](LOCAL_ENV.md).

Токена Hugging Face ещё нет? Создайте каталог `.hf-cache` в корне репозитория и положите туда свой
токен (`hf auth login` кладёт его в `%USERPROFILE%\.cache\huggingface\token`; скопируйте его в
`.hf-cache\token`) либо задайте `HF_HOME` на свой общий кэш. **Токен не печатать и не коммитить.**
`HF_HOME` — это каталог `.hf-cache`: токен лежит в `$env:HF_HOME\token`, а снапшоты моделей — в
`$env:HF_HOME\hub`, поэтому `HF_HUB_CACHE` указывает на подпапку `hub`.

## Шаг 1. Собрать генераторы (нужно только для пересборки датасета)

`build.ps1` на этой машине **запустить нельзя** — выполняйте логику инлайн:

```powershell
$javac = if ($env:JAVA_HOME) { "$env:JAVA_HOME\bin\javac.exe" } else { "javac" }
$java  = if ($env:JAVA_HOME) { "$env:JAVA_HOME\bin\java.exe"  } else { "java" }
$core  = Get-ChildItem -File dataset\generator\dev\captcha\*.java | % FullName   # общие классы: без них RU-дерево не собирается

& $javac -encoding UTF-8 -d build\classes    -sourcepath dataset\generator    $core (Get-ChildItem -Recurse -Filter *.java dataset\generator    | % FullName)
& $javac -encoding UTF-8 -d build\classes_ru -sourcepath dataset\generator_ru $core (Get-ChildItem -Recurse -Filter *.java dataset\generator_ru | % FullName)
```

> **Не пересобирайте датасет, если не хотите его переписать.** Генераторы **не засеяны**: при
> пересборке картинки будут другими (шрифты AWT те же, случайные значения — новые), а
> `labels.jsonl` и `dataset/out/index.html` в git изменятся. Датасет — артефакт, а не функция.

## Шаг 2. Перегенерировать и провалидировать датасет

```powershell
& $java "-Djava.awt.headless=true" -cp build\classes    dev.captcha.Gen      dataset\out    500 --jobs 36
& $java "-Djava.awt.headless=true" -cp build\classes    dev.captcha.Validate dataset\out
& $java "-Djava.awt.headless=true" -cp build\classes_ru dev.captcha.Gen      dataset\out_ru 500 --jobs 36
& $java "-Djava.awt.headless=true" -cp build\classes_ru dev.captcha.Validate dataset\out_ru
python tools\restore_real_shots.py     # вернуть real_shots/ после пересборки
```

`Gen <outDir> <count>` рисует все генераторы, пишет PNG, `labels.jsonl` на тип и `dataset/out/index.html`.
`Validate <outDir>` печатает `n / minColors / blank / dupes / labels` по типам. Все три работают
headless. Генераторы описывают **46 типов** (34 в `dataset/out/` + 12 в `dataset/out_ru/`); на
диске сейчас отрендерено **25 типов × 10 000 = 250 000 PNG** + **517** эталонных скриншотов.

`--jobs 36` — параллельный рендер (по умолчанию столько же: `min(ядер, 64)`).

Хотите **больше** картинок (1 000 на тип и т. д.) — см. раздел
[«Увеличить датасет»](#увеличить-датасет): там команда с `--jobs 36`, проверки, перезаливка на
Hugging Face и три правила, которые нельзя забыть.

## Шаг 3. Проверить метки и полосы

```powershell
python tools\check_labels_and_roi.py dataset\out
python tools\check_labels_and_roi.py dataset\out_ru
python tools\check_band_vs_answer.py dataset\out_ru
```

Правило полосы и контракт `labels.jsonl` — [`docs/DATASET_FORMAT.md`](DATASET_FORMAT.md);
термины (`text` vs `answer`, группы A/B/C) — [`docs/GLOSSARY.md`](GLOSSARY.md).

## Увеличить датасет

`dev.captcha.Gen` рисует **параллельно**: флаг `--jobs N` — сколько потоков рендера
(по умолчанию `min(ядер, 64)` = **36** на этой машине; `--jobs 1` — старое последовательное
поведение). Измерено: **`dataset/out` 120.1 с → 16.1 с (×7.5)** и
**`dataset/out_ru` 562.6 с → 24.1 с (×23.3)** на 36 воркерах — отчёт
[`reports/GEN_PARALLEL.md`](../reports/GEN_PARALLEL.md).

> ⚠️ **Генераторы не засеяны.** Перерисовка даёт **другие пиксели** тех же 46 типов. Это не
> «тот же датасет, но больше» — это новый датасет. Три правила, которые нельзя забыть, — внизу.

Все команды — **из корня репозитория** (каталог, где лежат `AGENTS.md` и `dataset/`).
Если папки `build\classes` / `build\classes_ru` ещё нет — сначала [Шаг 1](#шаг-1-собрать-генераторы-нужно-только-для-пересборки-датасета).

### 1. Отрисовать оба дерева

`<count>` — сколько картинок **на тип** (на диске сейчас 10 000; в примере ниже — 500 для скорости).

```powershell
$java = if ($env:JAVA_HOME) { "$env:JAVA_HOME\bin\java.exe" } else { "java" }

& $java "-Djava.awt.headless=true" -cp build\classes    dev.captcha.Gen      dataset\out    500 --jobs 36
& $java "-Djava.awt.headless=true" -cp build\classes_ru dev.captcha.Gen      dataset\out_ru 500 --jobs 36
```

### 2. Вернуть эталонные скриншоты `real_shots/`

Перерисовка **стирает** `dataset\out_ru/*/real_shots/` — а это 517 чужих скриншотов, на которых
опираются реконструированные генераторы. Вернуть их:

```powershell
python tools\restore_real_shots.py
```

### 3. Провалидировать оба дерева

`Validate <outDir>` печатает `n / minColors / blank / dupes / labels` по типам.

```powershell
& $java "-Djava.awt.headless=true" -cp build\classes    dev.captcha.Validate dataset\out
& $java "-Djava.awt.headless=true" -cp build\classes_ru dev.captcha.Validate dataset\out_ru
```

### 4. Проверить метки и полосы

```powershell
python tools\check_labels_and_roi.py dataset\out
python tools\check_labels_and_roi.py dataset\out_ru
python tools\check_band_vs_answer.py dataset\out_ru
```

### 5. Перезалить датасет на Hugging Face

Без перезаливки картинки на диске и на HF разойдутся (см. правило 1 ниже).

```powershell
# из корня репозитория: токен в $HF_HOME\token, снапшоты моделей — в $HF_HOME\hub
$env:HF_HOME      = (Resolve-Path .\.hf-cache).Path
$env:HF_HUB_CACHE = Join-Path $env:HF_HOME "hub"

python tools\upload_dataset.py             # загрузить (батчи по типам, сравнение по sha256)
python tools\upload_dataset.py --verify    # проверить удалённое дерево
```

### Три правила, которые нельзя забыть

1. **Перерисовка = новые пиксели.** Модель надо обучать **из той папки, в которую отрисовали**
   (здесь — `dataset\out` и `dataset\out_ru`; датасет — артефакт машины), и после перерисовки
   датасет **обязательно перезалить на HF**. Иначе на диске и в опубликованном датасете будут
   разные картинки, и «продолжение» обучения увидит другие данные, чем те, что видела модель.
2. **Правило полосы.** Полоса, которая не помещается в кадр, — **не полоса**: `roi` = `null`.
   Неправильная полоса хуже, чем её отсутствие (на ней модель не обучается), а `Validate` такую
   ошибку **не ловит** — ловят python-чекеры и глаза (`dataset\out\index.html`).
3. **`real_shots` — восстановить, но никогда не публиковать.** `python tools\restore_real_shots.py`
   после **каждой** перерисовки; в датасет на Hugging Face и в публичный репозиторий
   `real_shots/` **не идут** (это чужие скриншоты).

### Сколько это занимает

Рендер на 36 потоках (`--jobs 36`), измерено на этой машине:

| картинок на тип | `dataset\out` | `dataset\out_ru` | всего |
|---|---|---|---|
| **500** (сейчас на диске) | ≈ 16 с | ≈ 24 с | **≈ 40 с** |
| **1 000** | ≈ 32 с | ≈ 48 с | **≈ 80 с** |

Последовательно (без `--jobs`) тот же 500-на-тип снимался **120 с + 563 с ≈ 11 минут**.

## Шаг 4. Обучить — две разные ветки

### 4a. Наша модель CRNN+CTC с нуля

```powershell
.venv-gpu\Scripts\python.exe train\train.py --trees both --epochs 80 `
    --val-types "haq/mapcha/map" "CaptchaVerifyZ/map"
```

Разбор кривой потерь, плато all-blank CTC, правило полосы — [`train/AGENTS.md`](../train/AGENTS.md)
и [`train/README.md`](../train/README.md). Измеренный результат большого прогона:
1.000 на типах, на которых учили, и **0.372 медиана / 0.381 micro** на 4 невиданных типах
(`reports/TRAINING_CRNN_BIG.md`).

### 4b. Дообучение PP-OCRv6 (то, что опубликовано)

```powershell
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --out train\run_ppocr\big `
    --epochs 20 --batch-size 32 --lr 1e-5 --head-lr 1e-5 `
    --workers 6 --eval-every 1 --save-every 100 --max-minutes 36
```

* `--lr 1e-5` — **не поднимайте до 1e-4**: при 1e-4 дообучение ухудшало метрику (0.600 → 0.410).
* Первые ~41 с скрипт тратит на **нулевой шаг** (замер предобученной модели). Ориентир:
  медиана **≈ 0.588**, micro **≈ 0.56**. Если ниже 0.3 — сломан вход (кроп по полосе, BGR, нормализация).
* Сплит — **по целым плагинам**, никогда random split.

### Остановка и продолжение

| как | что происходит |
|---|---|
| `--max-minutes N` | мягкая остановка: скрипт доходит до конца эпохи, пишет `ckpt\final.pt`, выходит с кодом 0 |
| Ctrl+C | теряется только текущий батч; все `ckpt\step_*.pt` валидны |
| потерялось окно | `Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*\.venv-gpu\*" } | Stop-Process -Force` |

Продолжение — **та же команда, тот же `--out` и те же гиперпараметры**, плюс `--resume`:

```powershell
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --out train\run_ppocr\big `
    --epochs 20 --batch-size 32 --lr 1e-5 --head-lr 1e-5 `
    --workers 6 --eval-every 1 --save-every 100 --max-minutes 120 --resume
```

`--resume` берёт **новейший** файл из `ckpt\` и восстанавливает модель + оптимизатор + scheduler +
GradScaler + номер эпохи и шага — это точное продолжение, а не «начать заново». `--epochs` при
продолжении должен быть **тем же**: OneCycleLR рассчитан на `steps_per_epoch × epochs`.
`--init-from` — другое: загружает **только веса** и создаёт **новый** цикл обучения с новым LR.

## Шаг 5. Оценить без обучения

```powershell
# нулевой шаг: меряем предобученную модель на наших типах и выходим
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --out train\run_ppocr\zerostep `
    --zero-step --limit-per-type 20
```

> ⚠️ `--eval-only` **в одиночку** не делает того, что читается в названии: он только пропускает
> нулевой шаг, после чего обучение идёт дальше. Правильный флаг «оценить и выйти» —
> `--zero-step` **без** `--eval-only`.

Оценка обученного чекпоинта без обучения — в [`docs/HOW_TO_TRAIN.md`](HOW_TO_TRAIN.md) §4.2.

## Шаг 6. Интерполировать веса с базой (исторический рецепт)

```powershell
.venv-gpu\Scripts\python.exe train\soup_eval.py
```

Скрипт берёт чекпоинт PP-OCRv6, меряет 7 значений α тем же пайплайном (те же 7 удержанных типов,
те же 3 500 картинок) и пишет `soup.json` и `soup_best.pt`.

`θ(α) = α·θ_дообученной + (1−α)·θ_предобученной`; α = 0 — база, α = 1 — чистое дообучение.
Историческая сетка (старый рендер, 7 типов): 0.00 → 0.588 · 0.25 → 0.620 · **0.40 → 0.638** ·
0.50 → 0.614 · 0.60 → 0.592 · 0.75 → 0.542 · 1.00 → 0.480.

> ⚠️ **Текущая опубликованная модель `universal_v1` — без интерполяции (α = 1.0).** На 18 типах /
> 11 400 примерах она даёт median exact **0.8875**, CER 0.0344, micro 0.7797. Старый рецепт
> α = 0.4 с median 0.638 — история; сетка выше оставлена как запись того замера.

## Шаг 7. Экспортировать и опубликовать

```powershell
# из корня репозитория: токен в $HF_HOME\token, снапшоты моделей — в $HF_HOME\hub
$env:HF_HOME      = (Resolve-Path .\.hf-cache).Path
$env:HF_HUB_CACHE = Join-Path $env:HF_HOME "hub"

# экспорт весов в папку Hugging Face
.venv-gpu\Scripts\python.exe train\export_ppocr_hf.py --ckpt train\runs\ppocrv6\universal_v1\best.pt `
    --out build\hf_export --soup-alpha 1.0

# выкладка
hf auth whoami                                   # ✓ Logged in / user: Titlehhhh
hf upload Titlehhhh/captchaocr-ppocrv6 build\hf_export --repo-type model
```

> В `finetune_meta.json` текущей публикации стоит `"soup_alpha": 1.0` (чистое дообучение,
> без интерполяции). Старый экспорт с α = 0.4 больше не актуален.

Датасет на хаб выкладывается отдельно: `python tools\upload_dataset.py` (батчи по типам,
сравнение по **sha256**; `--dry-run` — план, `--verify` — проверка удалённого дерева).
Подробности — [`reports/HF_DATASET_UPLOAD.md`](../reports/HF_DATASET_UPLOAD.md),
[`tools/PUBLISH_HF.md`](../tools/PUBLISH_HF.md).

## Шаг 8. Браузерная демка

```powershell
.venv-gpu\Scripts\python.exe webapp\app.py      # затем откройте http://127.0.0.1:8765/
```

Закиньте PNG капчи (или выберите демо-картинку из списка типов) — получите предсказание, точность
по символам, золотой ответ и задержку. Сервер — только стандартная библиотека Python, офлайн.
Подробности — [`webapp/README.md`](../webapp/README.md).

## Что измерено и где это лежит

| файл | что в нём |
|---|---|
| `reports/HTML/index.html` | **единственный browsable-отчёт**: 46 типов картинками, таблицы моделей, все замеры, runbook |
| `reports/README.md` | индекс отчётов: что актуально, что устарело, что в `reports/archive/` |
| `../reports/bench_models/*.json` | единый протокол бенчмарка: 46 типов × 20 картинок, два режима подачи (полоса `roi` и целый кадр), exact match и CER. 12 чужих моделей |
| `reports/TRAINING_PPOCR_V6_BIG.md` | исторический рецепт PP-OCRv6: 0.588 → 0.480 → **0.638** (интерполяция α = 0.4); текущая `universal_v1` — α = 1.0, median 0.8875 |
| `reports/TRAINING_CRNN_BIG.md` | наш CRNN+CTC: 1.000 на обученных типах, 0.372 / 0.381 на невиданных |
| ~~TrOCR-отчёт (удалён `b13eabb`)~~ | TrOCR-small: не лучше и в 5 раз медленнее PP-OCRv6; числа — в `HANDOVER.md` §3.4 и `reports/README.md` |

Ключевой измеренный вывод: **решает кроппер, а не модель** — 0.5517 exact match по полосе против
0.0345 по целому кадру на одних и тех же 29 типах (в 16 раз хуже).

## Если нужна машина, а не человек

`AGENTS.md` — правила работы агентов в этом репозитории (оркестратор, владение файлами, бриф).
`agents/INDEX.md` — подробная карта репозитория для машины. `llms.txt` — короткая машинная карта.
Читать их **не обязательно**, чтобы пользоваться датасетом.

## Куда смотреть дальше

| Тема | Файл |
|---|---|
| Всё измерено, в одном отчёте | [`reports/HTML/index.html`](../reports/HTML/index.html) |
| Runbook обучения и публикации | [`docs/HOW_TO_TRAIN.md`](HOW_TO_TRAIN.md) |
| Как PNG доходит до модели | [`docs/INPUT_PIPELINE.md`](INPUT_PIPELINE.md) |
| Обзор ландшафта OCR/VLM/CTC-моделей | [`docs/OCR_MODELS_101.md`](OCR_MODELS_101.md) |
| Локальный тулчейн машины | [`docs/LOCAL_ENV.md`](LOCAL_ENV.md) |
| Где лежит датасет и как его скачать | [`docs/DATASET.md`](DATASET.md) |
| Контракт `labels.jsonl`, `text` vs `answer`, правило полосы | [`docs/DATASET_FORMAT.md`](DATASET_FORMAT.md) |
| Плагины, лицензии, режимы реконструкции | [`docs/PLUGINS.md`](PLUGINS.md) · [`docs/LICENSES.md`](LICENSES.md) |
| Дефекты апстрима | [`docs/UPSTREAM_DEFECTS.md`](UPSTREAM_DEFECTS.md) |
| Словарь терминов | [`docs/GLOSSARY.md`](GLOSSARY.md) |
| Обучение CRNN (флаги) | [`train/README.md`](../train/README.md) · [`train/AGENTS.md`](../train/AGENTS.md) |
| Публикация на Hugging Face | [`tools/PUBLISH_HF.md`](../tools/PUBLISH_HF.md) |
