# asyncdl — أداة تنزيل وكشط بـ asyncio و threads

أداة سطر أوامر بتنزّل عشرات اللينكات في نفس الوقت، بتحسب بصمة كل ملف، وبتطلّع بيانات من صفحات الويب في CSV أو JSON.

المشروع الرابع من مشاريع كورس **Python من الصفر** — المستوى بتاع التزامن (Concurrency).

## المشروع بيعمل إيه؟

1. **`download`** — بتقرا ملف فيه لينك في كل سطر، بتنزّل كل اللينكات مع بعض بـ `asyncio`، وبتعمل `manifest.json` فيه اللينك والحجم والبصمة (SHA-256) ووقت كل ملف.
2. **`scrape`** — بتفتح الصفحات مع بعض، وبتطلّع العنوان وعدد اللينكات وأي عناصر بتحددها بـ CSS selector، وتحفظهم CSV أو JSON.
3. **`bench`** — بتنزّل نفس اللينكات مرتين: مرة واحد ورا التاني، ومرة كله مع بعض، وتطبع الفرق. ده اللي بيوضّح لك ليه التزامن مهم أصلًا.

## الفكرة في سطر واحد

وقت التنزيل مش بيضيع في المعالجة، بيضيع في **الانتظار**: السيرفر بيجهّز الرد، والشبكة بتنقل البايتات، وإحنا قاعدين مستنيين. `asyncio` بيخلّي البرنامج يستغل وقت الانتظار ده ويفتح لينك تاني، بدل ما يقعد يبص على اللينك الأول.

## التثبيت

```bash
python -m venv .venv
source .venv/bin/activate      # على ويندوز: .venv\Scripts\activate
pip install -r requirements.txt
```

## التشغيل

### تنزيل

```bash
python -m asyncdl download urls.txt -o downloads -c 5
```

مخرجات حقيقية من تشغيل فعلًا:

```
[1/5] OK   https://example.com/ -> downloads/index.html (0.6 KB, 0.04s)
[2/5] OK   https://www.python.org/ -> downloads/index-1.html (51.8 KB, 0.04s)
[3/5] OK   https://httpbin.org/robots.txt -> downloads/robots.txt (0.0 KB, 0.20s)
[4/5] OK   https://httpbin.org/html -> downloads/html (3.7 KB, 0.20s)
[5/5] OK   https://httpbin.org/json -> downloads/json (0.4 KB, 0.20s)

خلصنا: 5/5 نجحوا، 56.4 KB في 0.21 ثانية
الملف اللي فيه كل التفاصيل: downloads/manifest.json
```

لاحظ `index-1.html`: الاتنين اسمهم `index.html`، فالأداة عملت اسم تاني بدل ما تدوس على الملف الأول.

### كشط

```bash
python -m asyncdl scrape urls.txt --selector h2 -o pages.csv
```

```
OK   https://www.python.org/  | Welcome to Python.org | لينكات: 216
     h2: Get Started | Download | Docs | Jobs | Latest News | Upcoming Events | Success Stories | Use Python for…
```

### المقارنة

```bash
python -m asyncdl bench urls_slow.txt -c 5
```

```
واحد ورا التاني: 5.49 ثانية (5/5 نجح)
كله مع بعض:      1.20 ثانية (5/5 نجح)
الفرق: أسرع 4.6× تقريبًا
```

خمس صفحات كل واحدة بتاخد ثانية على السيرفر: 5.5 ثانية واحد ورا التاني، و1.2 ثانية مع بعض. ده مش سحر، ده وقت انتظار اتوفّر.

## أوامر واختصارات

| الأمر | بيعمل إيه |
|---|---|
| `-o, --out` | فولدر التنزيل أو ملف النتايج |
| `-c, --concurrency` | كام لينك يتفتح مع بعض (افتراضي 5) |
| `--retries` | عدد المحاولات بعد فشل (افتراضي 3) |
| `--timeout` | أقصى وقت للّينك الواحد |
| `--force` | نزّل تاني حتى لو الملف موجود |
| `--selector` | CSS selector للكشط، زي `h2` أو `.price` |
| `--format` | `csv` أو `json` في الكشط |

## إزاي الأداة بتتعامل مع المشاكل

- **إعادة المحاولة:** أخطاء الشبكة و`429` و`5xx` بيتعادوا لوحدهم بانتظار متزايد (`retry_delay`)، مع رعشة صغيرة عشان ما نضربش السيرفر كله في نفس اللحظة.
- **حد للتزامن:** `Semaphore` بيمنع فتح 200 لينك مرة واحدة، وده أدب مع السيرفرات وأمان أكتر للجهاز.
- **تنزيل ناقص:** الملف بيتكتب في `.part` الأول وبعدين بيتغيّر اسمه، فمستحيل يبقى عندك ملف نصّه ناقص واسمه ملف سليم.
- **إعادة التشغيل:** لو الملف موجود، الأداة بتسيبه (resume بسيط) إلا لو قلت `--force`.
- **البصمة في threads:** قراءة الملف من الديسك عملية blocking، فبتتعمل في `ThreadPoolExecutor` عشان ما توقفش الـ event loop.

## asyncio ولا threads ولا processes؟

| الحاجة | الأداة المناسبة | ليه |
|---|---|---|
| انتظار الشبكة (تنزيل، API، داتابيز) | `asyncio` | الوقت كله انتظار، مش حساب |
| شغل blocking مش async (قراءة ملفات، مكتبات قديمة) | threads | بيتنقل بره الـ event loop |
| حساب ثقيل في Python نفسه (تشفير، معالجة صور) | processes | الـ GIL بيمنع threads من الجري الحقيقي مع بعض |

الـ threads في المشروع ده مستخدمة في الحالة التانية بس. لو حسبت SHA-256 لملفات ضخمة وحابب تسرّع أكتر، الحل processes مش threads.

## الاختبارات

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

```
................
16 passed in 6.97s
```

الاختبارات بتفتح سيرفر محلي جوه الاختبار نفسه (من غير نت)، فبتشتغل في أي مكان: أسماء الملفات، البصمة، إعادة المحاولة بعد `503`، الـ `404`، والـ resume.

## هيكل المشروع

```
04-async-downloader/
├── asyncdl/
│   ├── __init__.py
│   ├── __main__.py      # python -m asyncdl
│   ├── cli.py           # أوامر: download / scrape / bench
│   ├── engine.py        # محرك التنزيل + البصمات
│   └── scraper.py       # الكشط والتحليل
├── tests/
│   ├── conftest.py      # سيرفر محلي للاختبارات
│   ├── test_engine.py
│   └── test_scraper.py
├── urls.txt
├── requirements.txt
└── guide_async_downloader.pdf   # دليل المشروع من الفكرة للإنتاج
```

## جرّب بنفسك

1. خلّي `-c 20` وشوف المخرجات بتتغيّر إزاي، وبعدين جرّب `-c 1`.
2. ضيف `--depth` تخلّيه ينزّل لينكات الصفحة نفسها (زحف بسيط).
3. ضيف عمود `status` للكشط، وخلّيه يطلّع كود الرد لكل صفحة.
4. اعمل rate limit (عدد طلبات في الثانية) واختبره على سيرفر محلي.

الدليل الكامل (الهدف، خطوات البناء، ومسار المشروع للإنتاج): [`guide_async_downloader.pdf`](guide_async_downloader.pdf)
