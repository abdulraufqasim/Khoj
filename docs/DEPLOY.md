# Deploying Khoj on Vercel

The dashboard is a FastAPI web app. The Python engine and the read-only synthetic
CSV files are deployed with it. User accounts, added accounts, and added payments
are stored in PostgreSQL; Vercel's local filesystem is not used for persistent
data.

## 1. Create a Neon database

1. Create a PostgreSQL project at [Neon](https://neon.tech/).
2. Copy its pooled connection string. Keep it private.

The app creates its tables the first time it connects. No manual SQL migration is
needed.

## 2. Import the GitHub repository

1. In Vercel, choose **Add New → Project** and import
   `abdulraufqasim/Khoj`.
2. Use the repository root as the root directory. Vercel should detect the Python
   app from `app.py` and `requirements.txt`.
3. Keep the default build settings.

## 3. Add environment variables

In **Project Settings → Environment Variables**, add these for Production (and
Preview if you will use preview deployments):

| Name | Value |
|---|---|
| `DATABASE_URL` | The Neon pooled PostgreSQL connection string |
| `SESSION_SECRET` | A private random value with at least 32 characters |
| `SETUP_CODE` | A separate long, private code used once to create the first admin |

Generate random values locally, for example in PowerShell:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Run it separately for `SESSION_SECRET` and `SETUP_CODE`. Do not put either value
in a committed file or share them in a public issue.

## 4. Deploy and create the admin

Deploy the project. Open the Vercel URL, enter `SETUP_CODE`, and create the first
admin account. The setup code is not the admin password. After setup, remove or
rotate `SETUP_CODE` in Vercel if you no longer need it, then redeploy.

Vercel can redeploy automatically when changes are pushed to `main`.

## Local development

Install the root requirements, then set the same environment variables in
PowerShell and start the app:

```powershell
$env:DATABASE_URL = "your Neon connection string"
$env:SESSION_SECRET = "a private value at least 32 characters long"
$env:SETUP_CODE = "a different private setup code"
python -m uvicorn app:app --reload
```

Open `http://127.0.0.1:8000`. Never commit real environment values.

## Data and limitations

- The bundled `data/` CSV files are synthetic and read-only. The admin data-source
  page describes this fixed dataset; Vercel cannot switch to an arbitrary local
  folder.
- User accounts and added payments survive deployments because they live in Neon.
- Keep Neon credentials and the setup code private. Use a strong, unique
  `SESSION_SECRET`.
