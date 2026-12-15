# Idempotency, Conflict Codes & Error Handling

## Idempotency Rules

- **Mutating requests:** Clients send `Idempotency-Key` header (or `session_id` on `POST /reservations`). Replaying the same key with the same payload returns the stored response (`200`/`201`) without re-running side effects.
- **Gateway callbacks:** Repeated callbacks for the same `(provider, authority)` or `(provider, track_id)` acquire a row lock (`SELECT ... FOR UPDATE`), see `status == "verified"`, and return `200 OK` idempotently without double-confirming or double-emitting `booking.payment_succeeded`.
- **Outbox dedupe:** Every side effect enqueues an `outbox_events` row with a unique `dedupe_key` (`{booking_id}:{effect}:{transition_id}`).

## Standard HTTP Status & Error Envelope

Return a consistent JSON error body across all `/api/v1` routes:

```json
{
  "error": {
    "code": "SLOT_UNAVAILABLE",
    "message": "بازه زمانی انتخاب‌شده هم‌اکنون رزرو شده است.",
    "details": {}
  }
}
```

| HTTP Status | Error `code` | Typical cause |
|---|---|---|
| `400 Bad Request` | `INVALID_INPUT` | Malformed phone/date/time, missing `reason` on policy-required cancel/reject |
| `401 Unauthorized` | `UNAUTHORIZED` | Missing/invalid bearer token or invalid HMAC signature on inbound webhook |
| `403 Forbidden` | `FORBIDDEN` | Role/ownership scope violation (`admin-panel.yaml`) or outside cancellation cutoff |
| `404 Not Found` | `NOT_FOUND` | Unknown `reservation_id` or `business_id` |
| `409 Conflict` | `SLOT_UNAVAILABLE` / `INVALID_TRANSITION` | Overlap exclusion violation (`bookings_no_overlap_excl`), no seats left, or illegal state move |
| `422 Unprocessable Entity` | `VALIDATION_ERROR` | Pydantic schema or required `ServiceQuestion` validation failure |
| `429 Too Many Requests` | `RATE_LIMITED` | Session or IP exceeds burst limit |
| `502 Bad Gateway` | `UPSTREAM_ERROR` | Temporary gateway or external provider failure (never auto-confirm booking) |
