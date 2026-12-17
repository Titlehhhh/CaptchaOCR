# CaptchaOCR: распознавание капч Minecraft

![Капчи Minecraft, отрендеренные Java-генераторами проекта: цифры, слова и карты в стиле плагинных антиботов](assets/hero.png)

![BotFilter/map](assets/sample-01.png)![CaptchaVerifyZ/map](assets/sample-02.png)![LimboFilter/map](assets/sample-03.png)![haq/mapcha/map](assets/sample-04.png)![GalleryCaptcha/ru-web](assets/sample-05.png)![sonar/complex](assets/sample-06.png)

*Рендеры генераторов проекта, не скриншоты игры. Английская версия: [README.md](README.md).*

[![dataset](https://img.shields.io/badge/dataset-240k_PNG-blue)](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
[![types](https://img.shields.io/badge/types-24-informational)](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset)
[![model](https://img.shields.io/badge/model-PP--OCRv6_medium-orange)](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium)
![end-to-end exact](https://img.shields.io/badge/end-to-end_exact-62%25-brightgreen)
![license](https://img.shields.io/badge/license-MIT_%2B_upstream-blue)

Нейросеть для распознавания капч Minecraft, обученная на датасете, который повторяет капчи настоящих антибот-плагинов. Java-генераторы в `dataset/generator` и `dataset/generator_ru` повторяют то, что рисуют 13 настоящих плагинов, и выдают 24 типа — 240 000 PNG-картинок, у каждой разметка: что вводит игрок и где строка с кодом. Попробовать модель в браузере можно на [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/), а [витрина с галереей и метриками](https://titlehhhh.github.io/CaptchaOCR/) показывает все опубликованные типы и то, как мерили точность.

[Установка](#установка) · [Использование](#использование) · [Что скачать](#что-скачать) · [Результаты](#результаты) · [Карта репозитория](#карта-репозитория) · [Где ещё почитать](#где-ещё-почитать)

## Установка

```powershell
git clone https://github.com/Titlehhhh/CaptchaOCR
cd CaptchaOCR
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

Нужен Python 3.13 и пакеты из `requirements.txt` (`transformers`, `torch`); GPU не обязателен. Веса модели — чекпоинт на 77 МБ. Генераторам нужен JDK 21.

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

`band.png` — вырезанная строка с кодом. Модель читает строку, а не картинку целиком.

```python
from huggingface_hub import snapshot_download
snapshot_download("Titlehhhh/captchaocr-dataset", repo_type="dataset", local_dir="data")
```

`image` — байты PNG, `answer` — код, который вводит игрок, `text` — что нарисовано, `roi` — рамка полосы с ответом; у типов без `roi` модель читает картинку целиком. Подробности — в [`docs/DATASET.md`](docs/DATASET.md).

## Что скачать

- **Датасет** — [Titlehhhh/captchaocr-dataset](https://huggingface.co/datasets/Titlehhhh/captchaocr-dataset): 24 типа, 240 000 строк, 13 плагинов, 13 parquet-шардов. Запись — картинка, код, который вводит игрок, нарисованный текст и координаты полосы с кодом там, где она есть.
- **Модель** — [Titlehhhh/captchaocr-ppocrv6-medium](https://huggingface.co/Titlehhhh/captchaocr-ppocrv6-medium): PP-OCRv6 medium, дообученный на этих рендерах, 19.1M параметров, чекпоинт 77 МБ, 18 762 выходных классов. Веса под Apache-2.0.
- **Демо в браузере** — [titlehhhh.github.io/CaptchaOCR/demo/](https://titlehhhh.github.io/CaptchaOCR/demo/): medium-модель и уменьшенный вариант работают прямо во вкладке через ONNX Runtime Web. Нажмите «Load model»; веса скачиваются с Hugging Face и кешируются в браузере.
- **Витрина с галереей и метриками** — [titlehhhh.github.io/CaptchaOCR/](https://titlehhhh.github.io/CaptchaOCR/): все опубликованные типы с ответом, областью и лицензией.
- **Локальное демо** — `.venv\Scripts\python webapp\app.py`, затем <http://127.0.0.1:8765/>. При первом запуске скачивает чекпоинт.
- **OpenAI-совместимый сервер** — `webapp/openai_server.py --port 8000`, затем `POST /v1/chat/completions` с картинкой; `"background": true` возвращает идентификатор задания. См. [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).

## Результаты

![картинка → полоса с кодом → текст](assets/pipeline.png)

Сквозной замер считает всю цепочку на 840 кадрах 21 стиля, а не только модель на уже вырезанной строке.

| строка взята из разметки (потолок) | строка найдена автоматически | вся картинка |
|---:|---:|---:|
| 66.79% | **62.26%** | 43.57% |

На вырезанных полосах с ответом medium-модель даёт медианный exact 0.8875, micro exact 0.7797 и CER 0.0344. PP-OCRv6 small по тому же рецепту показывает медианный exact 0.6925 против 0.8575 у medium: она примерно в 3.6 раза меньше и хуже на 16.5 пункта, поэтому не является заменой medium один к одному. Что модель умеет и где ошибается — в [`docs/MODEL.md`](docs/MODEL.md#what-works-and-what-does-not).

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

Код и документация под MIT ([`LICENSE`](LICENSE)), веса модели под Apache-2.0. Картинки датасета наследуют лицензию плагина, который воспроизводят, поэтому набор смешанный и часть плагинов запрещает коммерческое использование. См. [`NOTICE`](NOTICE) и [licence and provenance](docs/DATASET.md#licence-and-provenance). Метаданные цитирования — в [`CITATION.cff`](CITATION.cff).
