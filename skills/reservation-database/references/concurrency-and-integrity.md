# Concurrency, Constraints & Indexing Rules

## 1. Preventing Double Booking Under Concurrency

### Strategy A: Single-Capacity Resources (`seats_per_slot == 1`) — `gist_exclusion`
Enable PostgreSQL extension `btree_gist` and create an exclusion constraint so the database itself rejects overlapping holds/confirmations even across concurrent API workers:

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE bookings
  ADD CONSTRAINT bookings_no_overlap_excl
  EXCLUDE USING gist (
    resource_id WITH =,
    tstzrange(start_at_utc, end_at_utc, '[)') WITH &&
  )
  WHERE (
    resource_id IS NOT NULL
    AND state IN ('pending_approval', 'pending_payment', 'confirmed')
  );
```
*Note: `end_at_utc` includes the service's `buffer_after_minutes` (or buffers are stored explicitly and included in the range) so back-to-back bookings never violate cleanup/travel buffers.*

### Strategy B: Group / Multi-Seat Capacity (`seats_per_slot > 1`) — `row_lock_counter`
1. Lock the parent slot row inside the transaction:
   ```sql
   SELECT id, capacity, booked_seats
   FROM session_slots
   WHERE id = :slot_id
   FOR UPDATE;
   ```
2. If `booked_seats + requested_seats <= capacity`, increment `booked_seats` and insert booking in `pending_payment` / `pending_approval` / `confirmed`.
3. If full and `waitlist == true`, insert booking in `waitlisted` with `waitlist_position = waitlist_count + 1` and increment `waitlist_count`.
4. When a holding booking transitions to `expired`, `cancelled`, or `rejected`, decrement `booked_seats` atomically in the same transaction.

## 2. Payment Callback Idempotency (`payment_transactions`)
- Unique constraint on `(provider, authority)` (and `(provider, track_id)` where non-null).
- Callback handler executes `SELECT ... FROM payment_transactions WHERE provider = :p AND authority = :auth FOR UPDATE`.
- If `status == 'verified'`, return `200 OK` immediately without re-verifying with the gateway or re-emitting `booking.payment_succeeded`.

## 3. Essential Indexes

| Index name | Table & columns | Purpose |
|---|---|---|
| `ix_bookings_resource_agenda` | `bookings (business_id, resource_id, start_at_utc)` | Fast day/week admin calendar & availability overlap queries |
| `ix_bookings_hold_expiry` | `bookings (hold_expires_at_utc) WHERE state IN ('pending_payment', 'pending_approval')` | Partial index for the TTL expiration sweeper worker |
| `ix_bookings_customer_history` | `bookings (business_id, customer_id, start_at_utc DESC)` | Customer lookup & no-show history |
| `ix_outbox_pending_poll` | `outbox_events (status, next_attempt_at_utc) WHERE status IN ('pending', 'failed')` | Fast worker polling without full-table scans |
| `ix_audit_logs_booking` | `audit_logs (booking_id, occurred_at_utc DESC)` | Instant audit trail in admin booking drawer |

## 4. Append-Only Audit Log Protection
Enforce immutability on `audit_logs` via a PostgreSQL trigger blocking `UPDATE` and `DELETE`:
```sql
CREATE OR REPLACE FUNCTION forbid_audit_mutation() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs is append-only; UPDATE and DELETE are forbidden';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_logs_immutable
  BEFORE UPDATE OR DELETE ON audit_logs
  FOR EACH ROW EXECUTE FUNCTION forbid_audit_mutation();
```
