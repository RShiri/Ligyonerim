# LIGYONERIM — אנליטיקת הלגיונרים הישראלים

מעקב עונתי אחרי ארבעה שחקנים ישראלים באירופה, בעברית מלאה: **אוסקר גלוך**, **מנור סולומון**,
**ענאן חלאילי** ו**דניאל פרץ**. לכל שחקן דף משלו עם מפת מסירות, מפת בעיטות עם xG, מפת יצירת
מצבים עם xA, מעבר בין עונות והשוואה מול שחקנים אחרים. אותה ארכיטקטורה של
[XLALIGA](https://github.com/RShiri/XLALIGA) ו־XWORLDCUPTWIT, אבל סביב שחקן במקום סביב ליגה.

- אתר: `site/index.html` (הקובץ `index.html` בשורש מפנה אליו). ב־GitHub Pages: `https://rshiri.github.io/Ligyonerim/`
- תוכנית העבודה המלאה: [`PLAN.md`](PLAN.md)
- מדריך הפרויקט: [`CLAUDE.md`](CLAUDE.md)
- מקורות הנתונים: [`DATA_SOURCES.md`](DATA_SOURCES.md)

## מצב נוכחי

הקוד והאתר שלמים. **הנתונים שנמצאים כרגע במאגר הם נתוני הדגמה**, מפני שהסביבה שבה נבנה
הפרויקט חסומה ליציאה אל FotMob ו־WhoScored. כל קובץ נתונים מסומן ב־`provenance: "demo"`
ובאתר מוצג באנר אדום. שתי פקודות במחשב עם כרום מחליפות את זה בנתונים אמיתיים.

## התקנה והרצה

```bash
pip install -r requirements.txt

py legion/fotmob.py --resolve --profile --all          # מזהים + סכומי עונה (בלי דפדפן)
py legion/scrape_whoscored.py --all --season 2026-27   # זרם אירועים מלא (דורש כרום)
py legion/build_player_data.py                         # → site/data/<שחקן>/<עונה>.js
py legion/build_compare.py                             # → site/data/_peers/*.js
py legion/build_index.py                               # → site/data/_index.js

py -m http.server 8791    # ואז http://localhost:8791/site/index.html
```

לצפייה מיידית לפני סריקה:

```bash
py legion/make_demo_data.py && py legion/build_index.py
```

## מה יש באתר

| דף | תוכן |
|---|---|
| `site/index.html` | ארבעה כרטיסי שחקן, בורר עונה, ומסלול הקריירה של כל אחד |
| `site/player.html?p=<שחקן>&s=<עונה>` | לוח המחוונים, שלוש המפות, וטבלת המשחקים |
| `site/compare.html` | אחוזונים מול חברי קבוצה או מול העמדה בליגה, ולגיונר מול לגיונר |

בדף השחקן, לחיצה על שורה בטבלת המשחקים מסננת את כל המפות לאותו משחק, ולחיצה חוזרת חוזרת
לעונה כולה. דניאל פרץ מקבל סט מפות אחר, של שוער: מפת הבעיטות שהתקבלו עם PSxG ומפת החלוקה.

## מבנה

```
legion/          הצינור: רישום שחקנים, שולפים, בוני נתונים
  players.py            מי במעקב, מזהים לכל מקור, ציר זמן המועדונים
  fotmob.py             פרופיל וסכומי עונה, בלי דפדפן
  scrape_whoscored.py   זרם אירועים פר משחק, דורש כרום
  xg_model.py           חילוץ בעיטות ומסירות + ניקוד xG/xA/PSxG
  build_player_data.py  → site/data/<שחקן>/<עונה>.js
  build_compare.py      → site/data/_peers/<ליגה>_<עונה>.js
  build_index.py        → site/data/_index.js
  make_demo_data.py     מערך הדגמה מסומן
  git_ops.py            דחיפה אוטומטית של התוצרים
xg_core/         מודל ה־xA ברמת המסירה (עותק קנוני מ־XLALIGA)
xg_core_v3/      מודל ה־xG הפעיל (עותק קנוני מ־XLALIGA)
site/            האתר הסטטי: HTML, CSS, JS, ותיקיית data שנוצרת
```

## רישוי ושימוש הוגן

הסריקה נועדה לשימוש אישי. היו מנומסים מול השרתים: הסורק ממתין בין בקשות, מדלג על משחקים
שכבר נשמרו, ואין סיבה להריץ אותו יותר מפעם ביום.
