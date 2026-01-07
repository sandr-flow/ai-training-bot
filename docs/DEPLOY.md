# Deploying to Amvera

Step-by-step guide for deploying the bot on Amvera with webhook mode.

## Step 1: Repository Preparation

Ensure your repository contains:
- `bot.py` — entry point
- `requirements.txt` — dependencies
- `.env.example` — environment variable template

## Step 2: Create Project on Amvera

1. Go to https://amvera.ru
2. Create a new project
3. Connect your GitHub repository
4. Select branch (usually `main`)
5. Amvera will automatically detect Python from `requirements.txt`

## Step 3: Environment Variables

Add all variables from `.env` in the Amvera dashboard:

### Required

```
BOT_TOKEN=your_telegram_bot_token
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/dbname
AUTH_PASSWORD_USER=your_user_password
AUTH_PASSWORD_ADMIN=your_admin_password
```

### AI Providers

```
OPENAI_API_KEY=sk-your-key
GEMINI_API_KEY=your-gemini-key
```

### Webhook (required for Amvera)

```
WEBHOOK_ENABLED=true
WEBHOOK_HOST=https://your-app-name.amvera.ru
WEBHOOK_PATH=/webhook
WEBHOOK_PORT=80
```

Replace `your-app-name` with your actual Amvera application name.

### Google Sheets (optional)

**Option 1: File Path**
```
GSPREAD_SERVICE_ACCOUNT_FILE=gsa.json
```
The `gsa.json` file must be in the project root.

**Option 2: Base64 Encoding (recommended)**

Encode `gsa.json` to base64:
```bash
# Linux/macOS
base64 gsa.json > gsa.b64
cat gsa.b64

# Windows PowerShell
$content = Get-Content gsa.json -Raw
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($content))
```

Add to Amvera:
```
GSPREAD_SERVICE_ACCOUNT_JSON_B64=your_base64_encoded_json
```

Additional settings:
```
GSHEETS_SPREADSHEET_ID=your_spreadsheet_id
GSHEETS_SPREADSHEET_NAME=EMCO Stats
GSHEETS_SHARE_WITH=email1@example.com,email2@example.com
SHEETS_EXPORT_ENABLED=true
```

### Monitoring (optional)

```
SENTRY_DSN=https://your-sentry-dsn
SENTRY_ENV=production
METRICS_PORT=8000
```

## Step 4: First Deployment

After adding all variables:

1. Click "Deploy" in the Amvera dashboard
2. Wait for build and startup (1-3 minutes)
3. Check logs for errors

## Step 5: Verification

```bash
# Check health endpoint
curl https://your-app-name.amvera.ru/health
# Should return: OK

# Check Telegram webhook status
curl https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getWebhookInfo
```

Expected log messages:
```
Starting in webhook mode
Webhook set: https://your-app-name.amvera.ru/webhook
Webhook server started on port 80
```

## Step 6: Updating After Changes

```bash
git add .
git commit -m "Description of changes"
git push origin main
```

Amvera automatically:
1. Builds new version
2. Starts new container
3. Sends SIGTERM to old container
4. Waits for graceful shutdown (up to 30 sec)
5. Switches traffic

**Downtime:** < 5 seconds  
**Message loss:** 0 (Telegram queues messages)

## Local Development

For local testing, use polling mode:

```bash
# .env
WEBHOOK_ENABLED=false
DATABASE_URL=  (empty for MemoryStorage)
```

```bash
python bot.py
```

## Troubleshooting

**Webhook not working:**
1. Verify `WEBHOOK_HOST` (must be full HTTPS URL)
2. Check Amvera logs
3. Check firewall/DNS

**Message loss:**
- Ensure `drop_pending_updates=False` (already set)
- Check shutdown logs

**Slow shutdown:**
- Normal! Bot completes current tasks before stopping

**PostgreSQL SSL error: "tlsv1 alert no application protocol"**

This occurs when using `psycopg2` with `libpq` version 17+. Amvera requires version 16.

**Solution (already applied in project):**
1. `requirements.txt` pins `psycopg2-binary==2.9.9` (libpq v16)
2. `alembic/env.py` includes parameters:
   ```python
   'sslmode': 'prefer',
   'gssencmode': 'disable',  # Disables GSS encryption
   'connect_timeout': 30
   ```
3. Storage classes (`PostgresFSMStorage`, `PostgresStorage`) configure SSL for `asyncpg`

**If the issue persists:**
- Verify logs show `psycopg2-binary==2.9.9`
- Confirm `DATABASE_URL` is correct
- Add environment variable: `DATABASE_SSL_MODE=prefer`