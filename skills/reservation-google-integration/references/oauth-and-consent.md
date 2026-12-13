# OAuth and consent

Scope names, console UI and policies change. Confirm against Google's current documentation before shipping.

## Flow (per host)

Server-side authorization code flow. Each host connects their own calendar once from the admin panel.

1. Admin panel -> "Connect Google" -> server builds the auth URL with `access_type=offline`, a random `state` (stored in the session, checked on return), and the minimal scopes.
2. Add `prompt=consent` only when a new refresh token is needed (first connect, re-authorization, or changed scopes); not on every login.
3. Callback (HTTPS redirect URI registered in the Cloud project) verifies `state`, exchanges the code, stores the **refresh token encrypted** (key from env, e.g. `${TOKEN_ENCRYPTION_KEY}`); access tokens are short-lived and can live in memory/cache.
4. Record the connection: host id, Google account email, granted scopes, status `active`.

## Scopes (least privilege)

| Need | Scope |
|---|---|
| Create/update/delete booking events, Meet links | `https://www.googleapis.com/auth/calendar.events` |
| Read busy time for availability | `https://www.googleapis.com/auth/calendar.freebusy` |
| Incremental sync for push mode | `calendar.events` or a readonly Calendar scope |
| Identify the connected account (optional) | `openid`, `email` |

Avoid the full `https://www.googleapis.com/auth/calendar` scope unless a feature truly needs it (for example creating a dedicated calendar); broader scopes mean a heavier consent screen and verification review. Calendar scopes are typically in the sensitive category; check the current scope list.

## Consent screen status (decide this on day one)

| User type | Status | Consequence |
|---|---|---|
| Internal (Workspace org only) | n/a | No verification; only users in the org |
| External | Testing | Refresh tokens expire after 7 days; test-user cap of 100; unverified-app warnings. Dev/demo only |
| External | In production | Any Google user; sensitive scopes need Google verification before wide use |

Rule: a project that runs for real customers must not stay in External + Testing. Plan verification lead time (privacy policy, homepage, scope justification) before launch.

## Token lifecycle and re-authorization

- Refresh when the access token expires or on a 401 once; a refresh that returns `invalid_grant` means the grant is dead (revoked, expired in Testing, long-unused, password change with some scopes).
- On `invalid_grant`: set the connection `needs_reauth`, pause all sync jobs for that host (do not retry), notify the host (SMS/admin banner) with a reconnect link, and keep taking bookings normally.
- On reconnect: resume paused jobs; run a reconciliation pass (below) because events may have been missed.
- Disconnect: revoke the token at Google, delete the stored refresh token, optionally leave existing events in place (ask the host).

## Regional and policy checks

Whether Google APIs are reachable from the server's network, and whether a given Google account or Cloud project may use them, can vary by country and by sanctions rules. Treat it as an open question to test early (server-side call to the token endpoint and a calendar read with a test account), and keep `fallback: booking_only` so the product works without Google.

## Data handling

Customer data sent to Google is limited to the minimal event payload. Document it in the privacy policy; hosts should consent when they connect. Never put diagnosis, reason-for-visit, phone numbers or free-text notes in event titles or descriptions.
