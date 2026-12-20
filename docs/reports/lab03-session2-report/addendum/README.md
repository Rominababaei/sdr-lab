# پیوست جلسهٔ دوم رادیو FM، استریو و RDS

برای مطالعه، addendum.pdf را باز کنید. addendum.tex سند پیوست است و از همان پوشه با XeLaTeX کامپایل می‌شود. برای متن فارسی، سند از یکی از قلم‌های نصب‌شده مانند Vazirmatn، DejaVu Sans یا Amiri استفاده می‌کند. برای استفاده از Vazirmatn همراه بخش‌های قبلی، پوشهٔ fonts یکی از آن بسته‌ها را کنار addendum.tex قرار دهید.

~~~bash
xelatex addendum.tex
~~~

## محل مطالب در چهار گزارش قبلی

| بسته | مطالب مرجع |
| --- | --- |
| lab02_session2_part01_latex.zip | طیف بازسازی‌شدهٔ ایستگاه، پرسش‌های ۱ و ۲، و پاسخ اصلی پرسش ۹ در صفحهٔ ۵ زیر عنوان «پرسش گسترشی» |
| lab02_session2_part02_latex.zip | تحلیل جداسازی استریو، جدول و مدل خطای تأخیر، پرسش‌های ۳ تا ۵، ضبط تن چپ و کد بازسازی استریو |
| lab02_session2_part03_latex.zip | پرسش ۶، مشاهده‌های پنل و نرخ گروه RDS |
| lab02_session2_part04_latex_final.zip | پرسش‌های ۷ و ۸، منحنی و آستانهٔ خطا، برآورد عدم‌قطعیت، جدول نسبت توان حامل و سه ضبطِ پیمایش |

## محتوای پیوست

- ردیف‌های تکمیلی جدول پیش‌بینی و محاسبهٔ عددی توان و انحراف پایلوت برای پرسش ۹.
- شمارش‌های ثبت‌شده در پنجره‌های ۵ ثانیه‌ای برای پله‌های ۸۰ و ۸۱ دسی‌بل در data/rds_count_window_examples.csv و اثر پراکندگی آن‌ها در تحلیل حساسیت آستانه.
- نتایج شبیه‌سازی آفلاین جداسازی و SINAD روی ضبط‌ها در data/offline_stereo_receivers.csv، آزمون پیش‌تأکید، قطعه‌های دیکدشدهٔ متن رادیویی و دو گروه معتبر ضبط ۹۰ مگاهرتز.
- داده‌های محاسبات جدید در data، کدهای پیوست در analysis و نمودار آزمون پیش‌تأکید در figures.

## بازتولید محاسبات پیوست

راهنمای زیر فقط برای بازاجراست. PDF، عددها و نمودار در بسته آماده‌اند.

با Python 3.11 یا جدیدتر، NumPy، SciPy و Matplotlib، دو ZIP بخش دوم و بخش چهارمِ نهایی را در پوشه‌های جدا باز کنید. part2 و part4 مسیر آن پوشه‌ها هستند. مسیر station90 به فایل Team-00_lab02_90000000_240000_45.0_20261125T091757.cf32 از پیوست‌های خام جلسه اشاره دارد. کد پیوست، توابع بازسازی و فایل‌های ضبط‌شده را از همان پوشه‌ها می‌خواند.

~~~bash
python3 analysis/fm_exercises.py --part2 /path/to/part2 --part4 /path/to/part4
python3 analysis/additional_measurements.py --part2 /path/to/part2 --part4 /path/to/part4 --station90 /path/to/broadcast.cf32
~~~

اسکریپت زیر مخصوص بازپخش مستقیم با GNU Radio 3.10 و NumPy است. مسیر recordings به پوشه‌ای اشاره دارد که ضبط تن چپ بخش دوم و ضبط‌های قوی و ضعیف بخش چهارم با نام اصلی در آن قرار دارند. جدول ۲ نتایج مدل پایتونی PLL و اجرای مستقیم بلوک WBFM Receive PLL در GNU Radio را کنار هم نشان می‌دهد. داده‌های مقایسه در data/pll_comparison.csv با نرخ ورودی ۲۴۰ کیلونمونه بر ثانیه، نرخ صوت ۴۸ کیلونمونه بر ثانیه و ثابت زمانی واتأکید ۵۰ میکروثانیه آمده‌اند.

~~~bash
python3 analysis/gnuradio_benchmark.py --recordings /path/to/recordings --output replay_results
~~~

## منابع مشخصات

- [ITU-R BS.450-4، سامانهٔ پایلوت استریو](https://www.itu.int/rec/R-REC-BS.450/en)
- [IEC 62106-2:2021، بند ۶٫۳ و ساختار RadioText](https://www.fm-rds.org/rds-stuff/iec-62106-2-2021.pdf)
- [نمونهٔ رسمی گیرندهٔ استریوی GNU Radio](https://github.com/gnuradio/gnuradio/blob/main/gr-analog/examples/USRP_FM_stereo.grc)
