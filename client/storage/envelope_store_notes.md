## Envelope Overview

This client uses an _event timeline_ storage design for storing local message data. The idea is simple: every stored envelope is written into one timeline table, and the envelope-specific content is encoded as JSON and then encrypted into `sealed_payload`. This keeps the schema stable when new envelope types are added.

The design has three layers. `models/envelope.py` defines the envelope dataclasses. `storage/envelope_codecs.py` defines how each envelope type is mapped to and from one database row. `storage/envelope_store.py` handles generic persistence queries such as save, paging, unread counts, status updates, and message expiry cleanup.

## Why This Pattern

Previously, we used one timeline table plus multiple payload tables. That works for a small number of envelope types, but it grows badly. Every new envelope type needs a new table, new join logic, and more `if isinstance(...)` branches in the store. This pattern avoids that problem.

In this pattern, we introduce a **codec-registry design**. Each envelope type has a _codec_. The codec knows how to extract indexed row metadata such as `msg_id`, `status`, and `expire_at`, and also knows how to encode the envelope-specific payload. The main storage flow does not need to understand each envelope type in detail.

## Main Components

| Component | Responsibility |
| --- | --- |
| `models/envelope.py` | Defines envelope dataclasses such as `ChatMessageEnvelope` and `DestructTimerUpdateEnvelope`. |
| `storage/database_types.py` | Defines the unified timeline table `StorageRequiredEnvelopeTimelineRow`. |
| `storage/envelope_codecs.py` | Defines envelope codecs and the codec registry. |
| `storage/envelope_store.py` | Provides generic persistence operations and uses the registry internally. |

## Timeline Row Design

Each stored envelope becomes one row in `StorageRequiredEnvelopeTimelineRow`. Common query fields are stored as normal columns, while envelope-specific data is stored in `sealed_payload`.

| Column | Purpose |
| --- | --- |
| `owner_username` | Which local user owns this row. |
| `peer_username` | The chat peer for fast conversation queries. |
| `envelope_type` | The logical type, for example `chat_message`. |
| `sender`, `receiver` | Original envelope endpoints. |
| `sent_at` | Event time in the timeline. |
| `msg_id` | Indexed only when the envelope type needs message-level status updates. |
| `status` | Indexed only when the envelope type needs state such as `sent`, `delivered`, or `read`. |
| `expire_at` | Indexed only when the envelope type participates in self-destruct cleanup. |
| `sealed_payload` | Encrypted JSON payload for type-specific fields. |

This means we do not encrypt everything. We encrypt sensitive content, but we keep query keys in normal columns. For example, `message_text` is sealed, but `msg_id` is not. This is necessary because the database must be able to find rows for operations like `update_chat_message_status(...)`.

## Codec Pattern

The codec pattern keeps envelope-specific logic out of `EnvelopeStore`. A codec answers three questions: what type it handles, what payload it stores, and what indexed metadata should be promoted into row columns.

The core interface is small. A codec implements `to_payload(...)`, optional `to_metadata(...)`, and `from_row(...)`. The store asks the registry for the correct codec instead of using a long branch chain.

For example, a chat message codec stores `message_text` and `ttl` inside the encrypted payload, but promotes `msg_id`, `status`, and `expire_at` into indexed columns. In code, that looks like:

```python
class ChatMessageEnvelopeCodec(EnvelopeCodec[ChatMessageEnvelope]):
    envelope_type = EnvelopeType.CHAT_MESSAGE
    envelope_class = ChatMessageEnvelope

    def to_payload(self, envelope: ChatMessageEnvelope) -> dict[str, Any]:
        return {"message_text": envelope.message_text, "ttl": envelope.ttl}

    def to_metadata(self, envelope: ChatMessageEnvelope) -> EnvelopeRowMetadata:
        return EnvelopeRowMetadata(
            msg_id=envelope.msg_id,
            status=envelope.status.value,
            expire_at=envelope.expire_at,
        )
```

This is the main extension point. When a new envelope type is added, most of the work belongs here, not in the store.

## Registry Pattern

`EnvelopeCodecRegistry` maps both `EnvelopeType -> codec` and `envelope class -> codec`. This supports both directions of the persistence flow.

When saving, the store uses `codec_for_envelope(envelope)`. When loading, the store uses `codec_for_type(EnvelopeType(row.envelope_type))`. This gives one stable place for registration and removes the need for repeated manual type checks.

The default registry is created by `build_default_envelope_codec_registry()`. Today it registers chat messages, destruct timer updates, and message rejections. Later, friend request envelopes can be added in the same way.

## `EnvelopeStore` Responsibilities

`EnvelopeStore` is now simple. It should know how to run queries, but not how every envelope type works internally.

Its main responsibilities are:

| Method area | What it does |
| --- | --- |
| `save_envelope(...)` | Builds one timeline row and writes it. |
| `get_chat_page(...)` | Loads one conversation page by `owner_username + peer_username`. |
| `get_contacts_unread_counts(...)` | Counts unread chat messages using indexed row columns. |
| `update_chat_message_status(...)` | Updates one row by `msg_id`. |
| `get_next_chat_message_expire_at(...)` | Finds the next expiring chat message. |
| `delete_expired_chat_messages(...)` | Deletes expired chat messages. |
| `get_latest_destruct_timer_option(...)` | Finds the latest timer update event, then decrypts its payload. |

This separation is important. Query methods stay in the store because they operate on sets of rows. Type-specific encoding stays in codecs because it operates on one envelope at a time.

## Encryption Model

`sealed_payload` is produced by `SecretCipher`. The payload is first converted to compact JSON with `json.dumps(payload, separators=(",", ":"))`, then encrypted with associated data. The associated data binds the ciphertext to the row context: `owner_username`, `envelope_type`, `sender`, `receiver`, `sent_at`, and optionally `msg_id`.

This means the ciphertext is not just encrypted; it is also bound to its intended storage location. If someone moves a ciphertext blob to another logical row, decryption should fail because the associated data will no longer match.

## Why `peer_username` Exists

The old query shape often needed a bidirectional `sender/receiver` `OR` condition. That works, but it is not a clean indexing pattern. `peer_username` is a normalized conversation key for the local owner. It lets queries use simple filters such as `owner_username == ? and peer_username == ?`.

This improves the clarity of paging, unread count, timer lookup, and expiry cleanup. It is not part of the logical envelope content, but an optimization.

## Status and Expiry Rules

**Not every envelope type uses every indexed field.** 

| Envelope type | `msg_id` | `status` | `expire_at` |
| --- | --- | --- | --- |
| `ChatMessageEnvelope` | Used | Used | Used when self-destruct is enabled |
| `DestructTimerUpdateEnvelope` | `None` | `None` | `None` |
| `MessageRejectedEnvelope` | `None` | `None` | `None` |

This is intentional. For example, `DestructTimerUpdateEnvelope` is a configuration event in the chat timeline, not a tracked message with delivery state.

## How To Add a New Envelope Type

The expected workflow is small and predictable.

| Step | Change |
| --- | --- |
| 1 | Add the new envelope dataclass in `models/envelope.py`. |
| 2 | Add the new `EnvelopeType` mapping. |
| 3 | Add a codec in `storage/envelope_codecs.py`. |
| 4 | Register the codec in `build_default_envelope_codec_registry()`. |
| 5 | Update UI or service logic if the new envelope should be rendered or handled specially. |

In most cases, `storage/envelope_store.py` should not need new type branches anymore.

