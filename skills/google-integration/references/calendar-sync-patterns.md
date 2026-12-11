# Calendar sync patterns

## Workflow event -> Google action

| Workflow event | Action | Notes |
|---|---|---|
| `booking.confirmed` | `upsert_event` | Insert with derived id; 409 means it exists, so patch |
| `booking.cancelled` | `delete_event` | 404/410 = already gone = success |
| `booking.rescheduled` | `delete_event` (old booking) | The new booking creates its own event on its `confirmed` |
| `booking.completed`, `booking.no_show` | none | Keep the historical event |
| `booking.created`, `booking.pending_approval`, `booking.approved`, `booking.payment_pending` | none | Unconfirmed bookings must not appear; they may expire |

A trigger fires on the named event or on any transition entering the state it names: `booking.confirmed` means every transition into `confirmed`, whichever event caused it (`booking.payment_succeeded`, `booking.approved`, ...). Wire it by adding the effect `sync_google_calendar` to those transitions in `workflow.yaml`. The effect only enqueues an outbox job; it never calls Google inline.

## Outbox job

Fields: booking snapshot, action, attempts, state (`pending`, `retry`, `synced`, `failed`, `needs_reauth`), next attempt time, last error. A job is the unit of retry; the worker picks due jobs, calls Google, updates the state. Make jobs for the same booking run in order (a delete must not overtake its upsert).

## Idempotent event id

`event_id = base32hex(lowercase)("bk:" + booking_id)`. Calendar event ids accept base32hex characters (a-v, 0-9), length 5-1024. Also set `extendedProperties.private.booking_id` so events can be matched during reconciliation. Never use a random id per attempt.

## Event content

| Field | `privacy: minimal` (default) | `privacy: standard` |
|---|---|---|
| summary | `Booking <code>` | `<service> - <customer name>` |
| description | empty | service name only |
| attendees | none | customer email only if the business opts in |
| sendUpdates | `none` | `none` unless the business wants Google invitations |

## Meet link

Insert with `conferenceDataVersion=1` and `conferenceData.createRequest` (unique `requestId` derived from the booking id, `conferenceSolutionKey.type = hangoutsMeet`). Read the link from the created event (`hangoutLink` or the video entry point). The link exists in the host's event from creation; `release: before_start` only controls when the system sends it to the customer (for example 15 minutes before start). Check the create request status before trusting the link.

## Inbound availability

**`freebusy_on_demand` (default)**: when computing bookable slots, query busy intervals for the host's calendar over the requested range, cache for `cache_seconds` (about 60), and treat any overlap (plus buffer) as unavailable. Cost: one API call per cache miss per host. If the call fails, apply `fallback` (use booking-system availability only and flag staleness to the host).

**`push_sync` (later)**: use an events watch channel plus incremental sync. From Google's push-notification guide:
- the receiving URL must be HTTPS with a valid certificate (self-signed fails);
- each channel has a unique id you choose, an optional token you check on every notification, and an expiration;
- a `sync` message arrives first; notifications carry headers (channel id, resource id, expiration), not the changed data, so fetch changes with a sync token;
- there is no automatic renewal: create a new channel before the old one expires; the two overlap briefly, so deduplicate;
- a 410 on incremental sync means the sync token is invalid: drop local busy state and do a full resync;
- respond 2xx quickly and process asynchronously.
Run a scheduled renewal job (`channel_renew_before_hours`) and alert when a channel lapses.

## Host-side edits in Google

| Host action | Default policy | Reason |
|---|---|---|
| Deletes the booking event | `flag_host`: show an alert in the admin panel; booking stays confirmed | The customer was promised the slot; the host must decide |
| Moves or edits the event time | `flag_host` | Silent rescheduling breaks reminders and payments |
| Adds unrelated events | blocks availability via busy time | Intended behaviour |

## Error handling

| Response | Action |
|---|---|
| 401 | Refresh token once and retry; `invalid_grant` on refresh -> `needs_reauth`, pause host |
| 403 `rateLimitExceeded` / `userRateLimitExceeded`, 429 | Exponential backoff with jitter, then retry |
| 5xx | Same backoff |
| 409 on insert | Event id exists: patch instead |
| 404/410 on delete | Success (already gone) |
| 404/410 on patch | Event removed externally: apply the `on_external_delete` policy |
| Other 4xx | `failed`, keep the error, surface in the admin panel |

After `max` attempts the job is `failed`; it never blocks the booking.

## Reconciliation

Daily (and after a reconnect): list confirmed future bookings for hosts with sync on, compare against events found by `extendedProperties.private.booking_id`, enqueue upserts for missing ones and deletes for cancelled ones.
