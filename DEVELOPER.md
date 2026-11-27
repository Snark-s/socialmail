# Implementing a Socialmail client / Как написать свой клиент

Socialmail is an experimental, open social protocol transported over ordinary email. The reference client is not a required server or dependency. Code: MPL-2.0. Protocol specification and manifesto: CC0-1.0.

## Start here

- [SPEC.md](SPEC.md): wire format, state rules and versioned extensions. Later sections supersede older historical descriptions.
- [INTEROP.md](INTEROP.md): standards and interoperability notes.
- [MANIFESTO.md](MANIFESTO.md): design principles.
- [USER-GUIDE.md](USER-GUIDE.md): user workflow (Russian).

## Minimal independent implementation

1. Create an Ed25519 identity and store its private key safely. Use an existing email account as the delivery address.
2. Implement SMTP submission and read-only IMAP retrieval over authenticated TLS. Search for header `Socialmail-Version: 1`. Do not mark or move ordinary mail.
3. Parse MIME. Locate exactly one `application/vnd.socialmail.event+json` part. Decode UTF-8 JSON, reject duplicate keys and unknown versions/types, validate the payload and verify the signature before applying state. Match the signed author with the outer From address as described in the current reference parser.
4. Canonicalize unsigned JSON using the exact serialization specified in SPEC.md; sign the object excluding sig using Ed25519. Deduplicate by event UUID. Treat email headers and HTML as presentation, never as authorization.
5. Implement directed follow → explicit accept, unfollow, post, comment, react, relay. Keep trusted-key pins, consent states and a per-post recipient list. A new key is not proof of a person's identity.
6. Implement delete_post/delete_comment, history_request and address_move as specified in the extensions. Preserve original signed events and old key/address aliases. Reject invalid transitions. Never send history or private group material without authorization.
7. Support rich post blocks (0.5.0) as an optional extension: validate block order, payload, image data and size limits. Render text safely; only load external images after explicit permission. Older clients may reject rich posts; plain posts still use the original shape.

Use one recipient per email. No global directory, recommendations, advertising, tracking or hidden audience expansion. No central Socialmail server is required.

## Reference code map

| File | Responsibility |
|---|---|
| protocol.py | Event creation, canonical JSON, signatures, MIME and parsing |
| core.py | Store, trust, consent, SMTP and IMAP |
| rich_content.py | Ordered blocks, validation, images, safe HTML projection |
| lifecycle.py | Removal and history authorization |
| address_identity.py | Address migration and aliases |
| identity_backup.py | Encrypted local export/import |
| imap_folders.py | Optional UID MOVE sorting |
| friend_groups.py | Local groups and audience selection |
| client.py / block_editor.py | Windows-oriented Tkinter UI |

## Run and test

Windows: install Python 3.11+, run start.bat. For development create a venv, install requirements.txt and run:

```text
python -m unittest -v
python smoke_rich_editor.py
python examples.py
```

examples.py generates an example locally; tests use synthetic identities and mocked mail transport. Do not publish a real profile, password, key or captured mail. Test rich MIME parsing, signature tampering, recipient authorization, key changes, replay, duplicates, malformed attachments, out-of-order delivery and migration. Real cross-provider tests and an independent implementation are still needed.

## Security and scope

This is a draft, not a finalized standard. No end-to-end encryption, no robust multi-device synchronization, no guaranteed delivery, no fully negotiated capabilities, no formal security audit. Local working state contains an unencrypted private key. Verify security and privacy properties before production deployment. Consult the latest versioned sections of SPEC.md rather than treating older prototype notes as current requirements.

Contributions are welcome: file an issue for protocol ambiguities or propose an interoperable change with tests. Avoid adding centralized dependencies that are mandatory for participation.

## 0.5.3 additions
See the latest section of [SPEC.md](SPEC.md) for signed avatars and consent-based friend-list snapshots. `avatar_codec.py` validates embedded profile images; `friend_directory.py` implements explicit permissions. A new reader does not get earlier group posts automatically: group history requires current group membership and a deliberate author selection. [FAQ](FAQ.md) explains the end-user implications.

## 0.6.0 additions
The latest SPEC.md section defines signed `profile`, `direct_message`, and optional rich-post `album`. `social_features.py` implements local projections and contact authorization. Direct messages must never be relayed or included in post history. Album titles travel with individual posts; no server-side catalog or album-wide access grant exists. Tests: `test_social_features.py`, `smoke_social_pages.py`.

## 0.6.1 additions
`email_readers.py` implements opt-in ordinary-mail invitations, HMAC reply capabilities, MIME projections and manual comment approval. Do not treat a reply capability as an Ed25519 identity. `mail_comment` is signed by the post author and must be rendered as an unsigned reader comment, not as the reader's verified signature. Do not send the reader address to other participants. See SPEC.md for format, USER-GUIDE.md for workflow. Tests: test_email_readers.py, smoke_email_readers.py.
