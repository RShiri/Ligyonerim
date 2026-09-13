# מקורות הנתונים

## מקורות שהצינור פונה אליהם

| מקור | מה נלקח | דורש דפדפן |
|---|---|---|
| FotMob | פרופיל שחקן, רשימת עונות, סכומי עונה לכל מסגרת | לא |
| WhoScored | זרם האירועים המלא של המשחק: מסירות עם נקודת סיום, בעיטות עם מיקום בשער, דריבלים, פעולות שוער | כן |
| Understat | xG ברמת בעיטה כמקור הצלבה, בליגות שהוא מכסה | לא |
| XLALIGA, XEPL (האתרים האחים) | קובצי המשחק הנגזרים שהם מפרסמים מסריקת WhoScored של ליגה שלמה: בעיטות עם xG, מסירות עם נקודת סיום, דריבלים, הרכבים, דקות ודירוגים | לא |

האתרים האחים הם הדרך היחידה שבה הנתונים כאן מתעדכנים לבד: `legion/sync_siblings.py` רץ
פעם ביום ב־GitHub Actions ובונה מחדש כל עונה של אחד משלנו שהם מכסים. ה־xG בעונה כזו הוא
של האתר האח (אותו מודל `xg_core_v3`, שרץ שם על זרם האירועים המלא). ה־xA לכל מסירה מחושב
כאן מהגאומטריה ומארבעת הדגלים שנשמרו, ומקונן כך שסכום המשחק שווה למספר של האתר האח.

הסכומים שמוצגים באתר מחושבים אצלנו מזרם האירועים, ולא מועתקים ממקור חיצוני. ה־xG מגיע
מהמודל שב־`xg_core_v3`, ה־xA ממודל המסירות שב־`xg_core`, וה־PSxG נגזר מהם לפי מיקום הכדור
בשער. שלושתם עותקים של המודלים הקנוניים של XLALIGA, כדי ששלושת האתרים יישארו על אותו כיול.

## עובדות השחקנים שברישום

הנתונים שב־`legion/players.py` על מועדונים, ליגות ומעברים אומתו מדיווחים פומביים באוגוסט
2026. אלה העובדות, והמקורות שמהם נלקחו:

- **אוסקר גלוך** — עבר מזלצבורג לאיאקס באוגוסט 2025 בחוזה עד 2030, ונשאר באיאקס לעונת
  2026/27. ([Ajax](https://english.ajax.nl/articles/ajax-and-rb-salzburg-reach-agreement-on-oscar-gloukh),
  [Transfermarkt](https://www.transfermarkt.us/oscar-gloukh/profil/spieler/930571),
  [FotMob](https://www.fotmob.com/players/1337911/oscar-gloukh))
- **מנור סולומון** — עונת 2025/26 בהשאלה מטוטנהאם: ויאריאל עד ינואר, ואז פיורנטינה. באוגוסט
  2026 נמכר לווסטהאם, שירדה לצ׳מפיונשיפ בסוף 2025/26 יחד עם ברנלי וּוולבס.
  ([Wikipedia: Manor Solomon](https://en.wikipedia.org/wiki/Manor_Solomon),
  [Wikipedia: 2025–26 Premier League](https://en.wikipedia.org/wiki/2025%E2%80%9326_Premier_League),
  [Tottenham](https://www.tottenhamhotspur.com/news/1083585/manor-moves-to-west-ham),
  [Haaretz](https://www.haaretz.com/sports/2026-08-09/ty-article/israeli-soccer-star-manor-solomon-set-to-join-west-ham-from-tottenham/0000019f-e6b7-deab-afdf-eebfa44a0000),
  [Soccerway](https://us.soccerway.com/player/solomon-manor/v5LRVtuB))
- **ענאן חלאילי** — יוניון סן־ז׳ילואז מקיץ 2024, אלוף בלגיה 2025, ובאוגוסט 2026 נחתם
  בקריסטל פאלאס עד 2031. ([Crystal Palace](https://www.cpfc.co.uk/news/first-team/anan-khalaili-everything-you-need-to-know/),
  [Union SG](https://rusg.brussels/en/news/anan-khalaili-signs-four-seasons-union),
  [Wikipedia](https://en.wikipedia.org/wiki/Anan_Khalaili))
- **דניאל פרץ** — הושאל מבאיירן להמבורג לעונת 2025/26, עבר במחצית השנייה לסאות׳המפטון,
  ונרכש שם באופן קבוע ביוני 2026. ([Bundesliga](https://www.bundesliga.com/en/bundesliga/news/daniel-peretz-joins-hamburg-from-bayern-munich-hsv-transfer-33153),
  [Jerusalem Post](https://www.jpost.com/israel-news/sports/article-898510),
  [Bavarian Football Works](https://www.bavarianfootballworks.com/bayern-munich-transfer-news-rumors/211888/official-daniel-peretz-moves-from-bayern-munich-to-southampton))

המספרים העונתיים עצמם, לעומת זאת, לא נלקחו מהדיווחים האלה — הם נבנים בצינור מהמקורות
שבטבלה למעלה. כרגע שלוש עונות של סולומון אמיתיות (מהאתרים האחים) והיתר מערך הדגמה
מסומן, ראו `README.md`.

## הערות כיסוי

- **Understat** אינו מכסה את הליגה הבלגית ואת הליגה האוסטרית, ולכן לחלאילי בעונות
  2024/25–2025/26 ולגלוך בזלצבורג אין מקור xG חיצוני להצלבה. המודל המקומי עובד שם ממילא,
  אבל הכיול הכללי מוחל במקום כיול ייעודי לליגה.
- **מאגר ההשוואה** נבנה מהמשחקים שנסרקו בפועל, ולכן הוא מכסה את רוב השחקנים הקבועים בליגה
  אך לא את כולה. כל קובץ מאגר נושא את מספר המשחקים והקבוצות שמהם נבנה, והאתר מציג את זה
  מתחת לרדאר.
- **דקות משחק** מחושבות מאירועי החילוף ומהדקה האחרונה שנרשמה, כך שזמן פציעה נכלל. זה נכון
  לחישוב ל־90 דקות, אך עשוי להיות שונה בדקה־שתיים מהמספר הרשמי.
