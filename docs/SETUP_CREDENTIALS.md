# Credentials for real sign-in, mail and SMS

Put the values into `app/backend/.env` (ignored by Git) and restart `app/backend/dev/run_local.sh`.
Never commit them or send them in a chat. Everything works without them except the real service:
provider buttons are hidden, and mail and SMS are written to the local outbox (`/__outbox`).

## Google
1. <https://console.cloud.google.com> → new project → **Google Auth Platform** → audience
   *External*; add your own address as a test user.
2. **Clients** → create → *Web application*. Authorised redirect URI:
   `http://localhost:5173/api/auth/oauth/google/callback`
3. `CUE_GOOGLE_CLIENT_ID=…` and `CUE_GOOGLE_CLIENT_SECRET=…`

## GitHub
1. GitHub → Settings → Developer settings → **OAuth Apps** → new.
   Homepage `http://localhost:5173`, callback
   `http://localhost:5173/api/auth/oauth/github/callback`
2. `CUE_GITHUB_CLIENT_ID=…` and `CUE_GITHUB_CLIENT_SECRET=…`

## Mail from your own Gmail (free)
1. The Google account needs 2-Step Verification. Then <https://myaccount.google.com/apppasswords>
   → create an app password.
2. `.env`:
   ```
   CUE_SMTP_HOST=smtp.gmail.com
   CUE_SMTP_PORT=587
   CUE_SMTP_USER=you@gmail.com
   CUE_SMTP_PASSWORD=the app password, without spaces
   CUE_MAIL_FROM=Cue <you@gmail.com>
   ```
Gmail limits how many messages an account may send per day; that is enough for a course project.

## SMS (optional, paid)
Twilio account SID, auth token and a sender number: `CUE_TWILIO_ACCOUNT_SID`,
`CUE_TWILIO_AUTH_TOKEN`, `CUE_TWILIO_FROM`. The authenticator app and e-mail codes are free.

On another address, change `CUE_WEB_BASE_URL`, `CUE_ALLOWED_ORIGINS` and the callback URLs.
