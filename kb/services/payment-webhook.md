---
summary: payment-webhook service card with the PaymentWebhookFailures alert, signature-key components, metrics, noise and fix actions.
---

# Service card: payment-webhook

Company: Acme (fictional). Team: Payments.

## What it does

`payment-webhook` receives the callbacks of the payment provider (for example
`payment.succeeded`) and passes them on to the order system. The provider signs each
callback with one of its signing keys. The callback names the key id (`kid`).
`payment-webhook` checks the signature with the keys it has loaded from the secret
store. A callback with a bad signature is rejected with HTTP 401, and the provider
sends it again later.

## Components

| Component | What it is |
|---|---|
| `payment-webhook` | The callback receiver: signature check, then hand-over to the order system. |

Use the component name `payment-webhook` for this service. Its lines start with
`payment-webhook:`, except the TLS lines below.

## Alerts and metrics

| Alert | Rule |
|---|---|
| `PaymentWebhookFailures` | `max(payment_webhook_failure_ratio) > 0.2` |

| Metric | Meaning | Normal |
|---|---|---|
| `payment_webhook_failure_ratio` | Share of callbacks in the last 10 s that were rejected (0 to 1). | 0 |

Metric labels: `job` and `service_name` (`payment-webhook`).

A summary line every 10 s: `payment-webhook: N callbacks in the last 10s, N accepted, 0 rejected`.

```
cinipal-logs '{service_name="payment-webhook"} | severity_text=~"WARN|ERROR"' --since 15m
cinipal-metrics 'payment_webhook_failure_ratio' --since 30m
```

## Known background noise

- `TLS handshake error from ...: remote error: tls: bad certificate (peer=callbacks.psp.example.net)`
  at ERROR, every few seconds, for weeks. A health checker of the provider uses an old
  client certificate. Ticket open with the provider. It does not change the callbacks.
- `duplicate callback ignored id=evt-... type=payment.succeeded`: the provider sent a
  callback twice. Harmless.

## Fix actions (they need an Approve click)

| Action | Parameter | Target | What it does |
|---|---|---|---|
| `reload_signing_key` | `key_id`: the key id (`kid=<id>`) | `payment-webhook` | Loads one signing key of the provider from the secret store into payment-webhook. The keys it already has stay loaded. |
| `restart_service` | none | a service | Restarts the whole process. Last resort, by hand only. |
| `none` | none | - | No action on the list fits. A person decides. |

Do not turn off the signature check.
