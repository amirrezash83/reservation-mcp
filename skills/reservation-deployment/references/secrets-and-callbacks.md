# Secrets Matrix, Callbacks & Operational Checks

## Required Environment Variables by Integration

Derive `.env.example` strictly from active specs so users are never asked for unused keys:

| Component / Spec | Required `${ENV_VAR}` keys | Notes |
|---|---|---|
| Core (`always`) | `DB_PASSWORD`, `SECRET_KEY`, `APP_BASE_URL` | `SECRET_KEY` >= 32 random bytes |
| `sms.provider == kavenegar` | `KAVENEGAR_API_KEY` | Sender line lives in `sms.yaml` |
| `sms.provider == smsir` | `SMSIR_API_KEY` | Line number lives in `sms.yaml` |
| `sms.provider == melipayamak` | `MELIPAYAMAK_TOKEN` (or `MELIPAYAMAK_USER`, `MELIPAYAMAK_PASS`) | Matches `auth` mode in `sms.yaml` |
| `sms.provider == faraz` | `FARAZ_API_KEY` | Matches `api_generation` in `sms.yaml` |
| `payment == zarinpal` | `ZARINPAL_MERCHANT_ID` | 36-char UUID |
| `payment == zibal` | `ZIBAL_MERCHANT_KEY` | Merchant key from Zibal panel |
| `payment == snapppay` | `SNAPP_PAY_CLIENT_ID`, `SNAPP_PAY_CLIENT_SECRET`, `SNAPP_PAY_USERNAME`, `SNAPP_PAY_PASSWORD` | OAuth2 + basic credentials |
| `payment == digipay` | `DIGIPAY_CLIENT_ID`, `DIGIPAY_CLIENT_SECRET`, `DIGIPAY_USERNAME`, `DIGIPAY_PASSWORD` | Credit/IPG credentials |
| `google_calendar == true` | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Redirect URI must match Google Cloud Console |
| `webhooks.enabled == true` | `WEBHOOK_SIGNING_SECRET` | Used for `X-Signature-HMAC` header |

## Public Callback & Redirect URLs

When `domain` is configured (`https://{domain}`), surface these exact URLs for whitelisting in external panels:
- **ZarinPal callback:** `https://{domain}/api/v1/payments/callback/zarinpal`
- **Zibal callback:** `https://{domain}/api/v1/payments/callback/zibal`
- **SnappPay callback:** `https://{domain}/api/v1/payments/callback/snapppay`
- **DigiPay callback:** `https://{domain}/api/v1/payments/callback/digipay`
- **Google OAuth redirect:** `https://{domain}/api/v1/integrations/google/callback`
- **Inbound external action webhook (n8n/CRM):** `https://{domain}/api/v1/webhooks/inbound`

## Backup & Verification Rules

- **Database backups:** Daily `pg_dump -Fc` compressed dump stored outside the container volume with at least `7` days retention (`30` days recommended for healthcare/financial domains).
- **Post-deploy smoke checks (`test_reservation_system`):**
  1. `healthz_api`: `GET /healthz` returns `200` and confirms DB + Redis connectivity.
  2. `tls_certificate`: HTTPS handshake succeeds and certificate expiry > 14 days.
  3. `booking_dry_run`: Creates and cancels a synthetic test booking in `sandbox`/`dry_run` mode without charging or texting real users.
  4. `callback_reachability`: Payment and Google callback routes respond properly to unsigned/invalid test probes (`400`/`401`, never `502`/`404`).
