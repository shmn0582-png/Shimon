# Shimon

עוזר אישי ל-WhatsApp Business: קורא את ההודעות שלך, מזהה תזכורות, ושולח אותן בזמן.
תומך גם במענה אוטומטי על מילות מפתח.

## מה זה עושה

- ✅ קולט הודעות נכנסות מ-WhatsApp Business דרך Webhook של Meta
- 🧠 מזהה תזכורות בעברית ובאנגלית (עם Claude AI אם יש מפתח, אחרת בפורמט פשוט)
- ⏰ שולח את התזכורת חזרה לוואטסאפ בזמן שנקבע
- 💬 עונה אוטומטית להודעות עם מילות מפתח שתגדיר
- 📋 פקודות צ'אט: "רשימה" להצגת תזכורות, "מחק 5" למחיקה

## דוגמאות שימוש

```
אתה: "תזכיר לי בעוד שעה לקרוא לאמא"
שמעון: ✅ תזכורת #1 נקבעה ל-09/05/2026 21:30
       📝 לקרוא לאמא

אתה: "תזכיר לי מחר ב-9:00 ישיבה עם דני"
שמעון: ✅ תזכורת #2 נקבעה ל-10/05/2026 09:00
       📝 ישיבה עם דני

אתה: "רשימה"
שמעון: 📋 התזכורות שלך:
       #1 - 09/05 21:30 - לקרוא לאמא
       #2 - 10/05 09:00 - ישיבה עם דני
```

## דרישות הקמה (פעם אחת)

### 1. חשבון Meta + WhatsApp Business
1. היכנס ל-[Meta for Developers](https://developers.facebook.com/) וצור אפליקציה
2. הוסף את המוצר **WhatsApp** לאפליקציה
3. אמת מספר טלפון ביזנס ב-[Meta Business Manager](https://business.facebook.com/)
4. שמור את `Access Token` ואת `Phone Number ID`

### 2. כתובת ציבורית ל-Webhook
ל-Meta צריך URL ציבורי עם HTTPS. בפיתוח ניתן להשתמש ב-[ngrok](https://ngrok.com/):
```bash
ngrok http 8000
```
לפרודקשן - VPS עם תעודת SSL (Let's Encrypt וכו').

### 3. הגדרת הפרויקט
```bash
git clone <repo>
cd Shimon
python -m venv .venv
source .venv/bin/activate    # ב-Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# ערוך את .env עם הערכים שלך
```

### 4. רישום Webhook ב-Meta
בלוח הבקרה של האפליקציה ב-Meta:
- **Callback URL**: `https://<your-domain>/webhook`
- **Verify Token**: אותו ערך כמו `WHATSAPP_VERIFY_TOKEN` ב-.env
- **Subscribe** ל-`messages`

## הפעלה
```bash
python -m app.main
```
או:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## הגדרת `.env`

| משתנה | חובה | תיאור |
|-------|------|-------|
| `WHATSAPP_ACCESS_TOKEN` | ✅ | Access Token מ-Meta |
| `WHATSAPP_PHONE_NUMBER_ID` | ✅ | Phone Number ID של מספר הביזנס |
| `WHATSAPP_VERIFY_TOKEN` | ✅ | מחרוזת חופשית, תזין אותה גם ב-Meta |
| `ANTHROPIC_API_KEY` | ❌ | מפעיל זיהוי חכם של תזכורות בעברית חופשית |
| `OWNER_PHONE` | ❌ | מסנן: רק המספר הזה יכול לקבוע תזכורות |
| `TIMEZONE` | ❌ | אזור זמן (ברירת מחדל: `Asia/Jerusalem`) |

## מענה אוטומטי

הוסף שורות לטבלה `auto_replies` ב-DB. דוגמה:
```bash
sqlite3 shimon.db
> INSERT INTO auto_replies (keyword, response, enabled)
  VALUES ('שעות פתיחה', 'אנחנו פתוחים א-ה 09:00-18:00', 1);
```

## ארכיטקטורה

```
app/
├── main.py         # FastAPI - webhook, נתיבים
├── config.py       # קונפיגורציה מ-.env
├── db.py           # SQLite - הודעות, תזכורות
├── whatsapp.py     # לקוח Cloud API
├── parser.py       # זיהוי תזכורות (Claude + regex)
├── scheduler.py    # APScheduler - שליחת תזכורות בזמן
└── auto_reply.py   # מענה אוטומטי לפי מילות מפתח
```

## פיתוח נוסף (רעיונות)

- ממשק ווב לניהול תזכורות
- תזכורות חוזרות (כל יום, כל שבוע)
- אינטגרציה עם Google Calendar
- בוט תשובות מבוסס Claude שעונה במקומך לפי הקשר
