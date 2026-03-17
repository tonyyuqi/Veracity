# Message Model: `AnyMessage`

We try to package any kind of messages, including text messages, changes to the destruct timer, and 'seen' receipts, into a general data type, that is, the `AnyMessage` type.

The use of the `AnyMessage` data type follows these rules:
- Any `AnyMessage` object is immutable.
- Any `AnyMessage` object is serializable.
- `sent_at` represents the time the message was sent, not the time it was delivered or received.
- `ttl` carries different meanings depending on the type:
  - If `type` is `text`, `ttl` is the time to live of the message in seconds. 
  - If `type` is `destruct_timer_update`, `ttl` is the new value of the destruct timer, as well as the time to live of all subsequent messages.
- If `type` is `destruct_timer_update`, the message should not be destructed by either the sender or the receiver, regardless of the value of `ttl`.
- `sent_by` and `receiver` should always be usernames rather than contact names.
- Any `AnyMessage` object with the `type` of `timestamp` should not be sent to the network layer or the server.
- Any `AnyMessage` object with the `type` of `destruct_timer_update`, `timestamp`, or `read_receipt` should not carry any data payload.
