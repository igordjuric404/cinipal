# Slack message design: the incident entry

Source: a screenshot of a real incident.io entry that Milan gave on 28 Nov 2026. This file keeps the layout only. The content of the screenshot is not copied here: no names, no service names, no incident text. All example text below is fictional.

Use this layout for the first message that the incident tool (the stand-in) posts, and as the style guide for the Cinipal bot messages.

## Rules

- Every incident gets its own channel. Channel name: `inc-<number>-<alert name in lower case>`.
- The sender is the incident tool app, shown with the "APP" badge and a flame icon.
- One message holds three parts, split by divider lines: the summary, the fields, the buttons.
- Field names are bold. Each field starts with one emoji. One field per line.
- Values that are names of systems or teams are shown as inline code.
- Updates come as replies in the thread of this message.

## Part 1: title and summary

```
<status emoji> <AlertName>            (bold, larger; the status emoji is ✅ when closed, 🔥 when open)
*Problem*: one sentence. What broke.
*Impact*: one sentence. Who is affected, or "No confirmed user impact."
*Causes*: one sentence. Say "we suspect" until it is proven.
*Steps to resolve*: one or two sentences. What was done, and the follow-up.
```

Tone of the summary: plain, careful, honest about what is not confirmed.

## Part 2: fields (after a divider)

| Emoji | Field | Example value (fictional) |
|---|---|---|
| 🎛️ | *Type* | link to the incident tool |
| 🔥 | *Severity* | Minor |
| ⚛️ | *Root Cause System* | `price-cache` (inline code) |
| 📟 | *Status* | Investigating / Fixing / Closed |
| 🧑‍🚒 | *Incident Lead* | @Ana |
| 🤝 | *Triggered by* | link: Grafana Alerts |
| (Slack logo, use `:slack:`) | *Channel* | #inc-0042-staleprices |
| 🏷️ | *Team* | `Orders Platform` (inline code) |

## Part 3: buttons (after a divider)

Two buttons in one row: `🌐 Incident homepage` and `📬 Subscribe`.

## Example with fictional data

```
🔥 StalePrices
*Problem*: orders-sync serves stale prices.
*Impact*: Customers may see old prices at checkout.
*Causes*: Not known yet.
*Steps to resolve*: Investigation started.
---
🎛️ *Type*: Incident Tool
🔥 *Severity*: Critical
⚛️ *Root Cause System*: not known yet
📟 *Status*: Investigating
🧑‍🚒 *Incident Lead*: @Ana
🤝 *Triggered by*: Grafana Alerts
#️⃣ *Channel*: #inc-0042-staleprices
🏷️ *Team*: `Orders Platform`
---
[🌐 Incident homepage] [📬 Subscribe]
```

## Notes for the builder

- Block Kit: one `section` for part 1, a `divider`, one `section` (or `context` lines) for part 2, a `divider`, one `actions` block for part 3.
- Keep the block id `incident_alert` on the first section, so the test still finds the message.
- At the start of an incident, the alert message must not hold the answer. *Causes* and *Root Cause System* say "not known yet". The stand-in updates the message when the incident is resolved.
- Spec hard rule: fictional data only.
