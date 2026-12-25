# Steps only you can do

1. New database and a limited user (run in psql as postgres, use your own long password):

       CREATE ROLE lipbings_app LOGIN PASSWORD 'LONG_PASSWORD';
       CREATE DATABASE lipbings_secure OWNER lipbings_app;
       REVOKE CONNECT ON DATABASE lipbings_secure FROM PUBLIC;

2. Keep PostgreSQL off the public internet (listen_addresses = 'localhost', or the host's private URL).
3. New SECRET_KEY:  python -c "import secrets; print(secrets.token_urlsafe(50))"
4. Regenerate the Razorpay key and webhook secret in the Razorpay dashboard.
5. Change the postgres password and every admin password.
6. Server settings: DJANGO_SETTINGS_MODULE=LIPBINGS.settings.prod, ALLOWED_HOSTS=your domain,
   CLIENT_IP_HEADER=HTTP_X_FORWARDED_FOR (only behind your host's proxy).
