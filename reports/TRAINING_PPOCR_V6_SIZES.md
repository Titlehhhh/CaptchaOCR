# TRAINING_PPOCR_V6_SIZES — держит ли PP-OCRv6_small качество medium на нашей капче

**Дата:** 2026-12-06 · **Агент:** субагент `T-PPOCR-SIZES`
**Репозиторий:** `C:\Users\Title\Projects\CaptchaModel`
**Статус:** ✅ все три стадии завершены, GPU-прогоны закончены с кодом 0.

> **Главный вывод одной строкой:**
> **НЕТ. PP-OCRv6_small не держит качество medium.** После одинакового одностадийного
> дообучения small даёт median exact **0.6925** против **0.8575** у medium (на одном split,
> 22 удержанных типа), micro **0.5300** против **0.6434**, CER **0.0754** против **0.0279**.
> Small в 3.6 раза меньше по параметрам и в 1.5 раза быстрее на batch 32, но платит за это
> **−16.5 п.п. median exact** и проваливается ровно там, где нужен настоящий OCR:
> кириллица, рукописные/стилизованные шрифты, XProtect.

---

## 1. Что мерили — три стадии

| стадия | что | вход | чем |
|---|---|---|---|
| **A** | zero-shot готовых ONNX-моделей по единому протоколу bench | 25 типов × 20 = 500 кадров, режимы `band` и `frame` | `bench/bench_models.py` (onnxruntime, CPU) |
| **B** | zero-shot по **нашему сплиту дообучения** (`--zero-step`) | 22 удержанных типа × (1500 / 200) = 12 200 полос | `train/finetune_ppocr.py` (torch, GPU) |
| **C** | одностадийное дообучение small и контрольного medium **одним рецептом** | 16 обучающих типов, 20 794 полосы, 5 эпох | `train/finetune_ppocr.py` (torch, GPU) |

Модели: `PaddlePaddle/PP-OCRv6_{tiny,small,medium}_rec_safetensors` (torch) и
`PaddlePaddle/PP-OCRv6_{tiny,small,medium}_rec_onnx` (bench), Apache-2.0.

---

## 2. Датасет и важное расхождение: дерево сократилось с 46 до 25 типов

**На диске сейчас 25 типов** (`dataset/out` — 12, `dataset/out_ru` — 13), а не 46:

```
dataset\out\Archy-X\Krypton\map                            10000
dataset\out\InstantlyMoist\Captcha\textcaptcha             10000
dataset\out\JSH32\Minecaptcha\map                          10000
dataset\out\LagBug\XProtect\{code,map}                     10000
dataset\out\haq\mapcha\map                                 10000
dataset\out\irootdev\AnBot\captcha                         10000
dataset\out\jonesdevelopment\sonar\{complex,legacy,standard} 10000
dataset\out\just-captcha\ProstoCaptcha\map                 10000
dataset\out\ringoame196-s-mcPlugin\ReproductionCAPTCHA\map 10000
dataset\out_ru\BotFilter\map                               10000
dataset\out_ru\CaptchaVerifyZ\map                          10000
dataset\out_ru\GalleryCaptcha\{ru-numberword,ru-numberword-caption,ru-symbols,ru-web} 10000
dataset\out_ru\LimboFilter\{digits,map,symbols}            10000
dataset\out_ru\limbo-photo-3digit\{bold,flat,shadow-filled,shadow-hollow} 10000
```

**Следствия, которые надо держать в голове при чтении всех чисел ниже:**

1. `reports/bench_models/ppocrv6-medium.json` — **архивный замер на 46 типах / 920 кадрах**,
   сделан 2026-10-22. С новыми замерами он **несопоставим**.
2. `reports/bench_models/ppocrv6-small.json` и `ppocrv6-tiny.json` — сегодняшние, на **25 типах /
   500 кадрах** (`legacy104` = 80, `legacy64` = 40, а не 104/64: типов стало меньше).
3. Поэтому **medium перезамерен сегодня** на текущем дереве в
   `build/scratch/ppocr_sizes/bench_current/ppocrv6-medium.json` (тот же харнесс, дефолтный
   `--n 20`). Файл в `reports/bench_models/` **не перезаписан** — он остаётся архивом.
4. Сплит дообучения тоже изменился: удержано **6 типов** из `--val-types` (типа
   `laforetbrut/are-you-sure/code` в дереве больше нет) плюс 200 полос с каждого из 16 обучающих
   типов → **22 удержанных типа / 12 200 примеров**.

---

## 3. Стадия A — zero-shot по единому протоколу (25 типов, 500 кадров)

Команды:

```powershell
.venv-gpu\Scripts\python.exe bench\bench_models.py --models ppocrv6-small,ppocrv6-tiny
.venv-gpu\Scripts\python.exe bench\bench_models.py --models ppocrv6-medium `
    --sets full,legacy104,legacy64 --modes band,frame `
    --out build\scratch\ppocr_sizes\bench_current
```

### 3.1 Основная таблица (одно и то же дерево, одни и те же 500 кадров)

| модель | режим | набор | micro exact | micro CER | median exact | median CER | n | latency (CPU, ms) |
|---|---|---|---|---|---|---|---|---|
| **medium** (19.1M) | band | все 25 типов | **0.4260** | **0.4327** | 0.3000 | 0.2667 | 500 | 28.3 |
| **small** (5.3M) | band | все 25 типов | 0.3860 | 0.4569 | 0.2500 | 0.3333 | 500 | **8.5** |
| **tiny** (1.1M) | band | все 25 типов | 0.2880 | 0.5408 | 0.0500 | 0.4667 | 500 | **2.5** |
| **medium** | band | 17 типов с полосой | **0.4941** | **0.3914** | 0.6500 | 0.1667 | 340 | 28.3 |
| **small** | band | 17 типов с полосой | 0.4676 | 0.4105 | 0.6500 | 0.1667 | 340 | 8.5 |
| **tiny** | band | 17 типов с полосой | 0.3794 | 0.4718 | 0.4000 | 0.3667 | 340 | 2.5 |
| **medium** | frame | все 25 типов | 0.2460 | 0.6169 | 0.1000 | 0.7000 | 500 | 28.3 |
| **small** | frame | все 25 типов | 0.1920 | 0.6633 | 0.0000 | 0.7700 | 500 | 8.5 |
| **tiny** | frame | все 25 типов | 0.0780 | 0.7800 | 0.0000 | 0.8900 | 500 | 2.5 |
| **medium** | band | legacy (40) | 0.7000 | 0.0583 | — | — | 40 | 28.3 |
| **small** | band | legacy (40) | 0.6250 | 0.0808 | — | — | 40 | 8.5 |
| **tiny** | band | legacy (40) | 0.5250 | 0.1529 | — | — | 40 | 2.5 |

**Архивная строка (не сравнивать — другое дерево):**

| модель | режим | набор | micro exact | micro CER | median exact | n |
|---|---|---|---|---|---|---|
| medium (архив 22.10) | band | 46 типов | 0.4043 | 0.5662 | 0.5517 (по ROI-типам) | 920 |

### 3.2 Находка про tiny и «урезанный словарь»

Ожидание брифа («tiny почти везде 0 на кириллице из-за словаря 6906 классов») **подтвердилось
только для кириллических типов, и то не как отдельная беда tiny**:

* словарь **tiny: 6906 классов, кириллицы 0 знаков**; словарь **small: 18 710 классов,
  кириллицы тоже 0 знаков**. То есть по кириллице small и tiny неразличимы — оба её не знают,
  пока не сработает `--expand-charset`.
* tiny даёт **0.000** именно на кириллических типах (`GalleryCaptcha/ru-symbols`,
  `LimboFilter/symbols`) — и там же 0.000 у small.
* зато tiny **ненулевой** на латинице/цифрах: `CaptchaVerifyZ/map` 0.900, `ru-web` 0.850,
  `limbo-photo-3digit/*` 0.350–0.500, `BotFilter/map` 0.150. Значит «tiny = 0 везде» — неверно.
* дополнительно tiny даёт 0.000 на **цифровых** типах `LimboFilter/digits` и `LimboFilter/map`,
  где словарь ни при чём (там только цифры/латиница) — это провал по **стилю**, а не по словарю.
  Ровно те же нули у small, так что это свойство типа, а не размера модели.

**Вывод стадии A:** на порядке величины medium > small > tiny, но на `band/full` разрыв
small↔medium по median exact = 0, по micro exact = **4.0 п.п.**, tiny отстаёт сильнее всего.
Архивные 0.4043 medium на 46 типах с сегодняшними числами **не сравнимы**.

---

## 4. Стадия B — zero-shot на нашем сплите дообучения (`--zero-step`)

Тот же вход, что у дообучения, но без обучения: `--limit-per-type 1500 --holdout-per-type 200
--expand-charset --train-frames`, оценка по 22 удержанным типам / 12 200 полос.

```powershell
$common = @("--epochs","5","--batch-size","32","--lr","8e-6","--head-lr","8e-6",
  "--limit-per-type","1500","--expand-charset","--train-frames","--holdout-per-type","200",
  "--exclude-types","ru-numberword","ru-numberword-caption","LimboFilter/map",
  "--max-minutes","60","--save-every","400","--workers","0")
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --model PaddlePaddle/PP-OCRv6_small_rec_safetensors  @common --zero-step --out train\runs\ppocrv6\small_base
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --model PaddlePaddle/PP-OCRv6_medium_rec_safetensors @common --zero-step --out train\runs\ppocrv6\medium_base
```

| модель | median exact | median CER | micro exact | micro CER | типов / примеров |
|---|---|---|---|---|---|
| **medium base** | **0.7170** | **0.0827** | **0.6076** | **0.2131** | 22 / 12 200 |
| **small base** | 0.6371 | 0.1716 | 0.5442 | 0.2620 | 22 / 12 200 |

Даже **до** обучения medium опережает small на **8.0 п.п.** median exact и **6.3 п.п.** micro.
Это уже отвечает на вопрос «держит ли» отрицательно ещё на базовых весах.

---

## 5. Стадия C — дообучение одним рецептом

Рецепт (одинаковый для обеих моделей; `universal_v1` не воспроизводился — его первая стадия
`init_from` на диске отсутствует):

```
--epochs 5 --batch-size 32 --lr 8e-6 --head-lr 8e-6 --weight-decay 0.01 --grad-clip 1.0
--limit-per-type 1500 --holdout-per-type 200 --train-frames --expand-charset
--norm paddle --glyph-scale band --save-every 400 --max-minutes 60 --workers 0 --seed 42
--exclude-types ru-numberword ru-numberword-caption LimboFilter/map
```

### 5.1 Время, скорость, параметры, VRAM

| | small | medium |
|---|---|---|
| параметров (`model.parameters()`) | **5 275 238** | **19 134 326** |
| параметров (+ голова 18 762 после expand) | 5 281 530 | 19 144 362 |
| классов в чекпойнте | 18 762 | 18 762 |
| шагов обучения | 3 250 (5 эпох × 650) | 3 250 |
| время прогона | **38.9 мин** | **45.34 мин** |
| GPU img/s (из `result.json`) | **248.8** | **121.5** |
| step, мс | 128.6 | 263.2 |
| wall img/s (20 794 тренировочных картинки × 5 / время, вместе с eval) | ~44.5 | ~38.2 |
| VRAM, `nvidia-smi` (вся карта: idle-min → max) | **2 515 → 4 734 МБ** | **2 725 → 6 228 МБ** |
| VRAM, прирост над idle | ~2.2 ГБ | ~3.5 ГБ |
| упёрся ли в `--max-minutes 60` | нет | нет |

`torch.cuda.max_memory_allocated` во время обучения **не записан** — `ppocr_run.py` этого не
делает, а править `train/*.py` запрещено. Цифры VRAM выше — это `nvidia-smi` (вся карта, включая
рабочий стол), снятый отдельным сэмплером раз в 3 с. Inference-VRAM в torch — в §6.

### 5.2 Кривая (median exact на 22 удержанных типах)

| эпоха | small loss | small median | small micro | medium loss | medium median | medium micro |
|---|---|---|---|---|---|---|
| 1 | 1.5696 | 0.6425 | 0.4883 | 0.9021 | 0.8200 | 0.6286 |
| 3 | 1.1881 | 0.6875 | 0.5321 | 0.4408 | **0.8575** | 0.6434 |
| 4 | 1.1479 | **0.6925** | 0.5300 | 0.4101 | 0.8575 | **0.6456** |

* small растёт монотонно: 0.6371 → 0.6925, но **micro exact падает** относительно базы
  (0.5442 → 0.5300): часть типов улучшилась, часть просела.
* medium уже к эпохе 1 обгоняет свой base (0.7170 → 0.8200) и доходит до 0.8575; лучший чекпоинт —
  **эпоха 3** (по median; на эпохе 4 median тот же, CER чуть лучше). Обе модели **не** упёрлись в
  бюджет времени и прошли все 5 эпох.

### 5.3 Финальные метрики (best checkpoint, 22 типа / 12 200 примеров)

| модель | median exact | median CER | micro exact | micro CER | epoch |
|---|---|---|---|---|---|
| **small stage1** | **0.6925** | **0.0754** | **0.5300** | **0.2467** | 4 |
| **medium stage1** | **0.8575** | **0.0279** | **0.6434** | **0.1530** | 3 |

Прирост обучения к своей базе:

| | median exact | micro exact |
|---|---|---|
| small: base → stage1 | 0.6371 → 0.6925 (**+5.5 п.п.**) | 0.5442 → 0.5300 (**−1.4 п.п.**) |
| medium: base → stage1 | 0.7170 → 0.8575 (**+14.1 п.п.**) | 0.6076 → 0.6434 (**+3.6 п.п.**) |

**Medium выигрывает от обучения втрое сильнее** — и это главное: рецепт один, разница только в
ёмкости.

---

## 6. Latency и VRAM в inference (torch, GPU, одни и те же 200 полос)

Один и тот же прогон, одна машина (GTX 1080 Ti), 200 полос из holdout, `torch.cuda.synchronize()`
до и после каждого батча, fp16 autocast, вход — `PPOCRDataset` (полоса, `band`, norm `paddle`,
канва всегда 3×48×320). Скрипт: `build/scratch/ppocr_sizes/latency.py`.

| модель / чекпойнт | классов | batch 1, мс/кадр | batch 1, кадр/с | batch 32, мс/кадр | batch 32, кадр/с | VRAM alloc b1 / b32 |
|---|---|---|---|---|---|---|
| tiny base | 6 906 | 25.82 | 38.7 | **0.90** | **1 115.7** | 17.3 / 105.4 МБ |
| small base | 18 710 | 42.81 | 23.4 | 1.51 | 661.9 | 45.7 / 274.7 МБ |
| medium base | 18 710 | 41.65 | 24.0 | 2.32 | 431.1 | 127.1 / 355.3 МБ |
| **small stage1** | 18 762 | 39.49 | 25.3 | **1.61** | **621.5** | 45.8 / 274.7 МБ |
| **medium stage1** | 18 762 | 43.02 | 23.2 | **2.28** | **438.6** | 127.2 / 355.3 МБ |

Читать так:

* **batch 1 бесполезен для сравнения**: у всех ~40 мс, потому что кадр всегда дополняется до
  320 px по ширине, а время съедает фиксированный overhead запуска ядер, а не размер модели.
* **batch 32 — честное число**: small в **1.42×** быстрее medium на кадр (1.61 против 2.28 мс) и
  в **1.42×** быстрее по пропускной способности. Параметров при этом в 3.6 раза меньше.
* **Память**: small экономит всего ~80 МБ на batch 32 (274.7 против 355.3 МБ) — не в 3.6 раза,
  потому что активации задаёт ширина 320 px, а не число параметров. На batch 1 экономия 81 МБ.

---

## 7. Per-type: где именно small проседает

Exact match и CER на удержанных типах, best checkpoint каждой модели.

| тип (удержан) | small base | small stage1 | medium base | medium stage1 | Δ exact (m−s) |
|---|---|---|---|---|---|
| `out/Archy-X/Krypton/map` | 0.690 | 0.960 / 0.008 | 0.725 | **0.995** / 0.001 | **+3.5 п.п.** |
| `out/InstantlyMoist/Captcha/textcaptcha` | 0.100 | 0.155 / 0.577 | 0.100 | **0.235** / 0.445 | +8.0 п.п. |
| `out/JSH32/Minecaptcha/map` | 0.919 | 0.927 / 0.019 | 0.925 | **0.935** / 0.017 | +0.8 п.п. |
| `out/LagBug/XProtect/code` | 0.000 | 0.000 / 0.877 | 0.000 | **0.120** / 0.293 | **+12.0 п.п.** |
| `out/LagBug/XProtect/map` | 0.000 | 0.000 / 0.874 | 0.000 | **0.075** / 0.350 | **+7.5 п.п.** |
| `out/haq/mapcha/map` | 0.930 | 0.915 / 0.021 | 0.930 | **0.950** / 0.013 | +3.5 п.п. |
| `out/irootdev/AnBot/captcha` | 0.945 | 0.995 / 0.002 | 0.940 | 0.990 / 0.003 | −0.5 п.п. |
| `out/jonesdevelopment/sonar/complex` | 0.371 | 0.359 / 0.281 | 0.421 | **0.436** / 0.235 | +7.7 п.п. |
| `out/jonesdevelopment/sonar/legacy` | 0.288 | 0.215 / 0.421 | 0.342 | **0.481** / 0.219 | **+26.6 п.п.** |
| `out/jonesdevelopment/sonar/standard` | 0.291 | 0.178 / 0.492 | 0.487 | **0.267** / 0.391 | +8.9 п.п. |
| `out/just-captcha/ProstoCaptcha/map` | 0.215 | 0.525 / 0.101 | 0.295 | **0.800** / 0.037 | **+27.5 п.п.** |
| `out/ringoame196-s-mcPlugin/ReproductionCAPTCHA/map` | 0.710 | 0.955 / 0.009 | 0.710 | **0.995** / 0.001 | +4.0 п.п. |
| `out_ru/BotFilter/map` | 0.629 | 0.429 / 0.190 | 0.724 | **0.595** / 0.137 | +16.6 п.п. |
| `out_ru/CaptchaVerifyZ/map` | 0.953 | 0.980 / 0.006 | 0.957 | **0.990** / 0.003 | +1.0 п.п. |
| `out_ru/GalleryCaptcha/ru-symbols` | 0.000 | 0.015 / 0.718 | 0.000 | **0.535** / 0.200 | **+52.0 п.п.** |
| `out_ru/GalleryCaptcha/ru-web` | 0.910 | 0.915 / 0.020 | 0.930 | 0.915 / 0.017 | 0.0 п.п. |
| `out_ru/LimboFilter/digits` | 0.020 | 0.195 / 0.352 | 0.100 | **0.525** / 0.171 | **+33.0 п.п.** |
| `out_ru/LimboFilter/symbols` | 0.015 | 0.030 / 0.748 | 0.020 | **0.465** / 0.247 | **+43.5 п.п.** |
| `out_ru/limbo-photo-3digit/bold` | 0.710 | 0.890 / 0.042 | 0.840 | **0.945** / 0.018 | +5.5 п.п. |
| `out_ru/limbo-photo-3digit/flat` | 0.755 | 0.860 / 0.047 | 0.905 | **0.985** / 0.007 | **+12.5 п.п.** |
| `out_ru/limbo-photo-3digit/shadow-filled` | 0.660 | 0.860 / 0.050 | 0.835 | **0.970** / 0.013 | **+11.0 п.п.** |
| `out_ru/limbo-photo-3digit/shadow-hollow` | 0.645 | 0.890 / 0.040 | 0.825 | **0.965** / 0.012 | +7.5 п.п. |
| **медиана по 22 типам** | 0.6371 | **0.6925** | 0.7170 | **0.8575** | **+16.5 п.п.** |
| **micro по 12 200** | 0.5442 | 0.5300 | 0.6076 | **0.6434** | **+11.3 п.п.** |

**Small не выигрывает ни на одном типе, кроме `AnBot` (+0.5 п.п. — в пределах шума) и равного
`ru-web`.** Самые большие провалы small: кириллица (`ru-symbols` −52 п.п., `LimboFilter/symbols`
−43.5, `LimboFilter/digits` −33), `ProstoCaptcha` −27.5, `sonar/legacy` −26.6.

**Обе модели просели на «безполосных» типах** (`sonar/*`, `BotFilter`): small — на всех четырёх,
medium — на `sonar/standard` (−22 п.п. к своей базе) и `BotFilter` (−13 п.п.). Это тот же эффект,
что описан в `TRAINING_PPOCR_V6_BIG.md`: обучение на полосах уводит модель от «читать текст в
кадре». Но medium даже после просадки остаётся выше small почти везде.

---

## 8. Вердикт

**Использовать small вместо medium не стоит, если цель — качество.** Сводная таблица (все строки,
кроме tiny\*, — один и тот же протокол: 22 удержанных типа / 12 200 примеров; latency/VRAM — §6):

| строка | параметров | median exact | micro exact | CER median | CER micro | latency b1 / b32 | VRAM b32 | обучение |
|---|---|---|---|---|---|---|---|---|
| **medium base** | 19 134 326 | 0.7170 | 0.6076 | 0.0827 | 0.2131 | 41.65 / 2.32 мс | 355.3 МБ | — |
| **small base** | 5 275 238 | 0.6371 | 0.5442 | 0.1716 | 0.2620 | 42.81 / 1.51 мс | 274.7 МБ | — |
| **small stage1** | 5 281 530 | **0.6925** | **0.5300** | **0.0754** | **0.2467** | 39.49 / 1.61 мс | 274.7 МБ | 38.9 мин |
| **medium stage1** | 19 144 362 | **0.8575** | **0.6434** | **0.0279** | **0.1530** | 43.02 / 2.28 мс | 355.3 МБ | 45.34 мин |
| **tiny base\*** | 1 106 702 | 0.0500 | 0.2880 | 0.4667 | 0.5408 | 25.82 / 0.90 мс | 105.4 МБ | — |

\* tiny — **другой протокол**: стадия A (bench, band/full, 25 типов × 20 = 500 кадров); на
22-типовом сплите tiny не мерился, потому что `finetune_ppocr.py` не умеет его архитектуру.
Сравнивать его median/micro с четырьмя строками выше нельзя, сравнимы только latency/VRAM.

На одинаковом рецепте:

| | small | medium | разница |
|---|---|---|---|
| параметров | 5.3M | 19.1M | small в 3.6× меньше |
| 1 кадр, batch 32 | 1.61 мс | 2.28 мс | small в 1.42× быстрее |
| 1 кадр, batch 1 | 39.5 мс | 43.0 мс | практически одинаково |
| VRAM, inference b32 | 275 МБ | 355 МБ | small на 80 МБ меньше |
| время обучения | 38.9 мин | 45.34 мин | small на 14 % быстрее по wall |
| **median exact** | **0.6925** | **0.8575** | **−16.5 п.п.** |
| **micro exact** | **0.5300** | **0.6434** | **−11.3 п.п.** |
| **CER median** | **0.0754** | **0.0279** | хуже в 2.7× |

Small имеет смысл только там, где важна пропускная способность/память (краевые устройства,
очень большой поток), и где допустима ошибка ~31 % на этом сплите — причём на кириллице и
стилизованных шрифтах он проваливается почти полностью (0.015–0.03 exact). Он **не** «medium за
меньшие деньги»: разрыв в качестве больше, чем экономия в латентности.

---

## 9. Что НЕ проверено

* **Вторая стадия (`init_from` + replay-mix)**, как у `universal_v1`, — намеренно не делалась:
  артефакта первой стадии на диске нет, бриф запрещает его воспроизводить. Все числа — от base-весов
  с `--expand-charset`.
* **Интерполяция весов (WiSE-FT)** для small/medium stage1 не считалась.
* **Независимый held-out**: сплит тот же, на котором выбирался best checkpoint, поэтому абсолютные
  числа оптимистичны (как и в `TRAINING_PPOCR_V6_BIG.md`). Относительное сравнение small↔medium
  от этого не страдает: рецепт и сплит одинаковы.
* **`torch.cuda.max_memory_allocated` во время обучения** — не снят (нужна правка `train/*.py`);
  есть только `nvidia-smi` по всей карте и torch-пик в inference.
* **Обучение tiny** невозможно этим скриптом: `PPOCRV6TinyRecForTextRecognition` — **другая
  архитектура** (голова `fc1/fc2`, без SVTR-энкодера), `finetune_ppocr.py` всегда создаёт
  `PPOCRV6SmallRecForTextRecognition` и падает/теряет веса на tiny. Поэтому tiny есть только в
  zero-shot (стадия A). Это ограничение скрипта, а не измерение.
* **Квантование / ONNX int8** для small/medium — не делалось.
* **Датасет 46 типов** восстановить и перезамерить — не делалось; архивный medium оставлен как есть.

---

## 10. Что сломано / расходится с ожиданием

1. **Дерево датасета — 25 типов, не 46.** Все новые числа сняты на 25; архивный
   `reports/bench_models/ppocrv6-medium.json` (46 типов) несопоставим. Medium перезамерен в
   `build/scratch/ppocr_sizes/bench_current/` — `reports/bench_models/ppocrv6-medium.json`
   **не тронут**.
2. **`legacy104`/`legacy64` больше не 104/64**: 80 и 40 примеров, потому что типов меньше.
3. **Ожидание «tiny почти везде 0 на кириллице» неточно**: tiny=0 на кириллических типах и на
   `LimboFilter/*` (стиль), но 0.35–0.90 на латинских/цифровых. И у small кириллицы в словаре
   тоже **0 знаков** — tiny тут не хуже small по словарю.
4. **Инфраструктура:** на этой машине `tempfile.gettempdir()` падает для `.venv-gpu` python
   (`PermissionError` на `C:\Users\Title\AppData\Local\Temp`), из-за чего torch не импортируется.
   Прогоны сделаны с `TEMP`/`TMP`, указывающими в `build/scratch/ppocr_sizes/tmp`. Это окружение,
   не код репозитория.
5. **HF-кэш**: бриф указывал `.cache\huggingface\hub`, такого пути нет; реальный кэш —
   `.hf-cache\hub` (там уже лежали safetensors всех трёх размеров). Использован `.hf-cache`;
   `.env` не тронут.
6. **`.venv-gpu` python не может писать в `%TEMP%`, но bench-харнесс отработал** — он не
   импортирует torch.dynamo.

---

## 11. Воспроизведение

```powershell
$env:HF_HOME="C:\Users\Title\Projects\CaptchaModel\.hf-cache"
$env:HF_HUB_CACHE="C:\Users\Title\Projects\CaptchaModel\.hf-cache\hub"
$env:PYTHONIOENCODING="utf-8"
$env:TEMP="C:\Users\Title\Projects\CaptchaModel\build\scratch\ppocr_sizes\tmp"; $env:TMP=$env:TEMP

# A: zero-shot bench (medium — в scratch, чтобы не трогать архив)
.venv-gpu\Scripts\python.exe bench\bench_models.py --models ppocrv6-small,ppocrv6-tiny
.venv-gpu\Scripts\python.exe bench\bench_models.py --models ppocrv6-medium `
    --sets full,legacy104,legacy64 --modes band,frame --out build\scratch\ppocr_sizes\bench_current

# B: zero-step (см. §4)
# C: дообучение (см. §5)
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --model PaddlePaddle/PP-OCRv6_small_rec_safetensors `
    --epochs 5 --batch-size 32 --lr 8e-6 --head-lr 8e-6 --limit-per-type 1500 --expand-charset `
    --train-frames --holdout-per-type 200 --exclude-types ru-numberword ru-numberword-caption `
    LimboFilter/map --max-minutes 60 --save-every 400 --workers 0 --out train\runs\ppocrv6\small_stage1_v1
.venv-gpu\Scripts\python.exe train\finetune_ppocr.py --model PaddlePaddle/PP-OCRv6_medium_rec_safetensors `
    --epochs 5 --batch-size 32 --lr 8e-6 --head-lr 8e-6 --limit-per-type 1500 --expand-charset `
    --train-frames --holdout-per-type 200 --exclude-types ru-numberword ru-numberword-caption `
    LimboFilter/map --max-minutes 60 --save-every 400 --workers 0 --out train\runs\ppocrv6\medium_stage1_v1

# latency/VRAM (5 прогонов, 200 полос)
.venv-gpu\Scripts\python.exe build\scratch\ppocr_sizes\latency.py --arch small `
    --model PaddlePaddle/PP-OCRv6_small_rec_safetensors `
    --ckpt train\runs\ppocrv6\small_stage1_v1\best.pt `
    --ref-result train\runs\ppocrv6\small_stage1_v1\result.json `
    --out build\scratch\ppocr_sizes\lat_small_stage1.json
```

---

## 12. Файлы

| файл | что |
|---|---|
| `reports/TRAINING_PPOCR_V6_SIZES.md` | этот отчёт |
| `reports/bench_models/ppocrv6-small.json` | zero-shot small на текущих 25 типах (создан харнессом) |
| `reports/bench_models/ppocrv6-tiny.json` | zero-shot tiny на текущих 25 типах (создан харнессом) |
| `build/scratch/ppocr_sizes/bench_current/ppocrv6-medium.json` | перезамер medium на 25 типах (архивный не тронут) |
| `train/runs/ppocrv6/small_base/` | zero-step small (`zero_step.json`, `log.txt`) |
| `train/runs/ppocrv6/medium_base/` | zero-step medium (`zero_step.json`, `log.txt`) |
| `train/runs/ppocrv6/small_stage1_v1/` | обучение small (`result.json`, `best.pt`, `log.txt`, `ckpt/`) |
| `train/runs/ppocrv6/medium_stage1_v1/` | обучение medium (`result.json`, `best.pt`, `log.txt`, `ckpt/`) |
| `build/scratch/ppocr_sizes/latency.py` | замер latency/VRAM (вспомогательный, вне git) |
| `build/scratch/ppocr_sizes/lat_*.json` | результаты latency, 5 конфигураций |
| `build/scratch/ppocr_sizes/vram_{small,medium}.log` | сэмплы `nvidia-smi` раз в 3 с |
| `build/scratch/ppocr_sizes/stage{A,B,C}_*.log` | логи прогонов |

Репозиторий не коммитился; на Hugging Face ничего не публиковалось.
