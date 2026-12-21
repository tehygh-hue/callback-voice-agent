# Demo call transcript (simulated ConversationRelay session)

Generated: 2026-12-19 10:24 · CallSid CA-demo-0001 · from +1 206-555-0142

| # | Speaker | Utterance |
| --- | --- | --- |
| 1 | Agent (welcomeGreeting) | Thanks for calling Harbor Plumbing & Heating after hours. I can take down your details and book a technician for you right now. What's going on — a leak, a clogged drain, water heater, toilet, or something else? |
| 2 | Caller | Hi, my kitchen sink is leaking under the cabinet. |
| 3 | Agent | Got it — leak repair. Is it urgent, like water is actively leaking, or can it wait a day or two? |
| 4 | Caller | It's pretty urgent, water is pooling on the floor. |
| 5 | Agent | Thanks. I'll mark it urgent, so you're first in line. What day and time works best for you? We're open Monday through Saturday, 8 AM to 7 PM. |
| 6 | Caller | Tomorrow morning would be great. |
| 7 | Agent | I can do Monday, Dec 21, 8 to 11 AM, Monday, Dec 21, 11 AM to 2 PM, or Monday, Dec 21, 2 to 5 PM. Which one works best? |
| 8 | Caller | The first one, please. |
| 9 | Agent | Great, Monday, Dec 21, 8 to 11 AM is yours. May I have your name? |
| 10 | Caller | My name is Jane Doe. |
| 11 | Agent | Thanks, Jane Doe. I have the number you're calling from as (206) 555-0142. Is that the best number to reach you? |
| 12 | Caller | Yes, that's the best number. |
| 13 | Agent | What's the service address? |
| 14 | Caller | 12 Harbor Street, Seattle. |
| 15 | Agent | Let me confirm. Jane Doe, leak repair at 12 Harbor Street, Seattle. We'll come Monday, Dec 21, 8 to 11 AM. Estimated price is $150 to $350, with no call-out fee. Is that all correct? |
| 16 | Caller | Yes, that's all correct. |
| 17 | Agent | You're all set, Jane Doe. Your booking number is BK-1C4462. Leak repair is booked for Monday, Dec 21, 8 to 11 AM. The office will text you a reminder. Thanks for calling Harbor Plumbing & Heating — goodbye! |
| 18 | System | ConversationRelay end message → handoffData={"reasonCode": "booked", "bookingId": "BK-1C4462"} |

## Booking created

```json
{
  "id": "BK-1C4462",
  "created_at": "2026-12-19T10:24:58",
  "call_sid": "CA-demo-0001",
  "name": "Jane Doe",
  "phone": "2065550142",
  "address": "12 Harbor Street, Seattle",
  "service_key": "leak",
  "service_label": "leak repair",
  "urgent": true,
  "slot_key": "2026-12-21-0",
  "slot_human": "Monday, Dec 21, 8 to 11 AM",
  "price_low": 150,
  "price_high": 350,
  "status": "booked",
  "notes": "",
  "transcript": [
    {
      "role": "caller",
      "text": "Hi, my kitchen sink is leaking under the cabinet."
    },
    {
      "role": "agent",
      "text": "Got it — leak repair. Is it urgent, like water is actively leaking, or can it wait a day or two?"
    },
    {
      "role": "caller",
      "text": "It's pretty urgent, water is pooling on the floor."
    },
    {
      "role": "agent",
      "text": "Thanks. I'll mark it urgent, so you're first in line. What day and time works best for you? We're open Monday through Saturday, 8 AM to 7 PM."
    },
    {
      "role": "caller",
      "text": "Tomorrow morning would be great."
    },
    {
      "role": "agent",
      "text": "I can do Monday, Dec 21, 8 to 11 AM, Monday, Dec 21, 11 AM to 2 PM, or Monday, Dec 21, 2 to 5 PM. Which one works best?"
    },
    {
      "role": "caller",
      "text": "The first one, please."
    },
    {
      "role": "agent",
      "text": "Great, Monday, Dec 21, 8 to 11 AM is yours. May I have your name?"
    },
    {
      "role": "caller",
      "text": "My name is Jane Doe."
    },
    {
      "role": "agent",
      "text": "Thanks, Jane Doe. I have the number you're calling from as (206) 555-0142. Is that the best number to reach you?"
    },
    {
      "role": "caller",
      "text": "Yes, that's the best number."
    },
    {
      "role": "agent",
      "text": "What's the service address?"
    },
    {
      "role": "caller",
      "text": "12 Harbor Street, Seattle."
    },
    {
      "role": "agent",
      "text": "Let me confirm. Jane Doe, leak repair at 12 Harbor Street, Seattle. We'll come Monday, Dec 21, 8 to 11 AM. Estimated price is $150 to $350, with no call-out fee. Is that all correct?"
    },
    {
      "role": "caller",
      "text": "Yes, that's all correct."
    },
    {
      "role": "agent",
      "text": "You're all set, Jane Doe. Your booking number is BK-1C4462. Leak repair is booked for Monday, Dec 21, 8 to 11 AM. The office will text you a reminder. Thanks for calling Harbor Plumbing & Heating — goodbye!"
    }
  ]
}
```

## Metrics (this demo run)

```json
{
  "calls_answered": 1,
  "bookings": 1,
  "booked_calls": 1,
  "booking_rate": 1.0
}
```
