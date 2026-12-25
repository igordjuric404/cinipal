---
alerts: [PaymentWebhookFailures]
summary: PaymentWebhookFailures runbook for payment callback signatures rejected after a signing-key rotation; reload_signing_key with the missing kid.
---

# Runbook: payment callbacks fail the signature check (payment-webhook)

Alert: `PaymentWebhookFailures` (`payment_webhook_failure_ratio > 0.2`).

## Known pattern

Seen once before, in October 2026 (`incidents/2026-10-21-webhook-signing-key.md`). The
payment provider started to sign callbacks with a new signing key. `payment-webhook`
had not loaded that key yet, so it rejected every callback with HTTP 401. Loading the
new key from the secret store fixed it at once.

## Check

1. Look at `payment_webhook_failure_ratio` for the last 30 minutes.
2. Look at the `payment-webhook` errors. In this pattern they say `signature check
   failed, kid=<id> is not in the local key set`, and they name the keys that are loaded.
3. The key id that fails is the new key. It is not one of the loaded keys.
4. The TLS handshake errors of this service are old, known noise. They are not this pattern.

## Fix

Action `reload_signing_key` with the parameter `key_id` = the key id that fails the
check (the `kid` that is not in the local key set). It needs an Approve click. The
failure ratio drops to 0 within a few seconds.

## Do not

- Do not turn off the signature check.
- Do not restart `payment-webhook`: it would load the same old key set.
