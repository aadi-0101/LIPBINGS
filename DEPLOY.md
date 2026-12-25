# Render par deploy

1. Code GitHub par push karo (`.env` kabhi push nahi).
2. render.com: New > PostgreSQL, phir New > Web Service (apna repo).
3. Build command: `bash build.sh`
4. Start command: `gunicorn LIPBINGS.wsgi`
5. Environment variables:
   - DJANGO_SETTINGS_MODULE=LIPBINGS.settings.prod
   - SECRET_KEY, DATABASE_URL (Render Postgres ka Internal URL)
   - ALLOWED_HOSTS=yourapp.onrender.com
   - RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET
6. Admin banane ke liye apne computer se, DATABASE_URL me External URL dekar: `python manage.py createsuperuser`
7. Checkout ke liye admin me delivery Pincodes add karo.

Note: Render ki disk restart par reset hoti hai. Admin se upload ki hui photos ke liye persistent disk
(media folder) ya cloud storage lagao. Order expiry ke liye `python manage.py expire_orders` cron me chalao.
