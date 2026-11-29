---
runbook: webhook-signing-key
---
# Incident note: payment callbacks rejected, 21 Oct 2026

Service: `payment-webhook`. On call: Marko (team Payments). Status: resolved.

## What happened

At 09:05 every payment callback failed the signature check with HTTP 401.
`PaymentWebhookFailures` fired. The provider had started to sign with a new key id
that `payment-webhook` had not loaded. The loud TLS handshake errors of the same
service were old noise and did not change.

## Cause

The new signing key of the provider was not loaded in `payment-webhook`.

## Fix

Marko loaded the new key from the secret store (`reload_signing_key` with the key id
from the failing lines). The callbacks the provider sent again were all accepted.

## Follow-up

Ask the provider to announce key changes to team Payments a week before.
