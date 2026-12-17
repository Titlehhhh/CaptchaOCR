# CaptchaOCR: распознавание капч Minecraft

![Капчи Minecraft, отрендеренные Java-генераторами проекта: цифры, слова и карты в стиле плагинных антиботов](assets/hero.png)

![BotFilter/map](assets/sample-01.png)![CaptchaVerifyZ/map](assets/sample-02.png)![LimboFilter/map](assets/sample-03.png)![haq/mapcha/map](assets/sample-04.png)![GalleryCaptcha/ru-web](assets/sample-05.png)![sonar/complex](assets/sample-06.png)

*Рендеры генераторов проекта, не скриншоты игры. Английская версия: [README.md](README.md).*

[![dataset](https://img.shields.io/badge/dataset-270k_PNG-blue)](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
[![types](https://img.shields.io/badge/types-27-informational)](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
[![model](https://img.shields.io/badge/model-PP--OCRv6_medium-orange)](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium)
![micro exact](https://img.shields.io/badge/micro_exact-79.83%25-brightgreen)
![license](https://img.shields.io/badge/license-MIT_%2B_upstream-blue)

Нейросеть для распознавания капч Minecraft, обученная на датасете, который повторяет капчи настоящих антибот-плагинов. Java-генераторы в `dataset/generator` и `dataset/generator_ru` повторяют то, что рисуют 13 настоящих плагинов, и выдают 27 типов — 270 000 PNG-картинок, у каждой разметка: что вводит игрок и где строка с кодом. Четыре опубликованных типа `limbo-photo-3digit` отрендерены Python-генератором, которого нет в этом репозитории, поэтому генераторы в дереве не могут их пересобрать; см. [Локальные рендеры](docs/DATASET.md#local-renders). Попробовать модель в браузере можно на [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/), а [витрина с галереей и метриками](https://titlehhhh.github.io/CaptchaOCR/) показывает все опубликованные типы и то, как мерили точность.

[Установка](#установка) · [Использование](#использование) · [Что скачать](#что-скачать) · [Результаты](#результаты) · [Карта репозитория](#карта-репозитория) · [Где ещё почитать](#где-ещё-почитать)

## Установка

```powershell
git clone https://github.com/Titlehhhh/CaptchaOCR
cd CaptchaOCR
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Нужен Python 3.13 и пакеты из `requirements.txt` (`transformers`, `torch`); GPU не обязателен. В `requirements.txt` указан `--extra-index-url https://download.pytorch.org/whl/cu126`, поэтому закреплённая CUDA-сборка PyTorch ставится одной командой и работает в том числе на CPU. Для окружения только на CPU поставьте CPU-сборку той же версии PyTorch из <https://download.pytorch.org/whl/cpu>. Веса модели — чекпоинт размером 77 МБ. Генераторам нужен JDK 21. В Linux и macOS вместо `.venv\Scripts\python` используйте `.venv/bin/python`.

## Использование

```python
import torch
from PIL import Image
from transformers import PPOCRV6SmallRecForTextRecognition
from transformers import PPOCRV6SmallRecImageProcessor

REPO = "Titlehhhh/captchaocr-ppocrv6-medium"
model = PPOCRV6SmallRecForTextRecognition.from_pretrained(REPO).eval()
proc = PPOCRV6SmallRecImageProcessor.from_pretrained(REPO)
inputs = proc(images=[Image.open("band.png").convert("RGB")], return_tensors="pt")
with torch.no_grad():
    logits = model(**inputs)
print(proc.post_process_text_recognition(logits))
```

`band.png` — вырезанная полоса с ответом. Модель читает строку, а не картинку целиком.

```python
from huggingface_hub import snapshot_download
snapshot_download("Titlehhhh/captchaocr-dataset", repo_type="dataset", local_dir="data")
```

В каждой строке датасета есть колонки: `image` (байты PNG), `answer` (код, который вводит игрок), `text` (что нарисовано) и `roi` (рамка полосы с ответом); у типов без `roi` модель читает картинку целиком. Подробности — в [`docs/DATASET.md`](docs/DATASET.md).

## Что скачать

- **Датасет** — [Titlehhhh/captchaocr-dataset](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset): снимок (revision `16f05b6f65889a9aee179c4e62e92fafa2fc99f7`) содержит 27 типов, 270 000 строк, 13 плагинов, 14 parquet-шардов. Запись — картинка, код, который вводит игрок, нарисованный текст и координаты полосы с кодом там, где она есть.
- **Модель** — [Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium): PP-OCRv6 medium, дообученный на этих рендерах, 19.1M параметров, чекпоинт размером 77 МБ, 18 762 выходных классов. Веса под Apache-2.0.
- **Демо в браузере** — [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/): medium-модель и уменьшенный вариант работают прямо во вкладке через ONNX Runtime Web. Нажмите «Load model»; веса скачиваются с Hugging Face и кешируются в браузере.
- **Витрина с галереей и метриками** — [titlehhhh.github.io/CaptchaOCR/](https://titlehhhh.github.io/CaptchaOCR/): все опубликованные типы с ответом, областью и лицензией.
- **Локальное демо** — `.venv\Scripts\python webapp\app.py`, затем <http://127.0.0.1:8765/>. При первом запуске скачивает чекпоинт.
- **OpenAI-совместимый сервер** — `.venv\Scripts\python webapp\openai_server.py --port 8000`, затем `POST /v1/chat/completions` с картинкой; `"background": true` возвращает идентификатор задания. См. [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## Результаты

![картинка → полоса с кодом → текст](assets/pipeline.png)

Опубликованный medium-чекпоинт (`all24_v1`) обучен на 24 доступных для OCR типах датасета (3 типа «слово → число» исключены). Числа ниже получены на локальных рендерах из `dataset/out` и `dataset/out_ru`: полоса с ответом из разметки там, где у типа есть `roi`, иначе картинка целиком. Автоматический кроппер в них не участвует, а генераторы не засеяны, поэтому пересборка даёт другой набор картинок.

На сгруппированном holdout обучающего разбиения (24 доступных для OCR типа, 4 802 строки, жадное декодирование, лучшая эпоха 4) модель показывает медианный exact 0.9475, micro exact 0.8873, медианный CER 0.0153 и micro CER 0.0318.

На независимой выборке seed 42 по 200 строк на каждый из всех 27 типов (5 400 строк; 3 типа «слово → число» исключены из обучения и дают 0 на OCR) декодирование с подсказкой типа даёт:

| Декодирование | Медианный exact | Micro exact | CER |
|---|---:|---:|---:|
| Базовое жадное | 0.9300 | 0.7872 | 0.1391 |
| Жадное с маской | 0.9300 | 0.7876 | 0.1381 |
| Beam с маской | 0.9400 | 0.7893 | 0.1373 |
| TTA + beam с маской | 0.9450 | 0.7983 | 0.1350 |

TTA усредняет логиты для видов `id`, `vshift-1` и `vshift+1`; ширина beam — 5. PP-OCRv6 small — отдельный прогон (`small_kd_all_v2`, эпоха 1, шаг 1788), обученный на 22 типах обучения, включая стили sonar; в собственной one-stage оценке на 22 отложенных стилях он даёт медианный exact 0.6925, micro exact 0.5300 и CER 0.0754. Это другое разбиение, поэтому числа напрямую не сравнимы. Small примерно в 3,6 раза меньше, ошибается на кириллице и стилизованных шрифтах и не может напрямую заменить medium. Что модель умеет и где ошибается — в [`docs/MODEL.md`](docs/MODEL.md#what-works-and-what-does-not).

## Карта репозитория

| путь | что внутри |
|---|---|
| `dataset/generator/`, `dataset/generator_ru/` | Java-генераторы капч |
| `dataset/out/`, `dataset/out_ru/` | локальные рендеры и разметка; в git их нет |
| `train/` | код обучения и экспорт в Hugging Face |
| `webapp/` | локальное демо, детектор строки и OpenAI-совместимый сервер |
| `tools/` | загрузчик датасета, сборщик сайта, проверки согласованности |
| `docs/` | сайт, демо в браузере и страницы документации |

## Где ещё почитать

- [Витрина с галереей и метриками](https://titlehhhh.github.io/CaptchaOCR/)
- [Демо в браузере](https://titlehhhh.github.io/CaptchaOCR/demo/)
- [Модель, метрики и ограничения](docs/MODEL.md)
- [Формат датасета и лицензии](docs/DATASET.md)
- [Обучение и публикация](docs/TRAINING.md)
- [Разработка](docs/DEVELOPMENT.md)

## Лицензия

Код и документация под MIT ([`LICENSE`](LICENSE)), веса модели под Apache-2.0. Картинки датасета наследуют лицензию плагина, который воспроизводят, поэтому набор смешанный и часть плагинов запрещает коммерческое использование. См. [`NOTICE`](NOTICE) и [лицензии и происхождение](docs/DATASET.md#licence-and-provenance). Метаданные цитирования — в [`CITATION.cff`](CITATION.cff).
