"""M17-01: AES-256-GCM envelope encryption at rest. In-memory only, no network."""

import os

import pytest

from common.crypto import (
    CiphertextAuthenticationError,
    EnvelopeCipher,
    LocalKekProvider,
    MemoryOrgKeyRepository,
    decrypt_json_value,
    decrypt_text_value,
    encrypt_bytes,
    encrypt_json_value,
    encrypt_text_value,
    is_encrypted_json,
    is_encrypted_text,
)
from app import audit
from app.store import MemoryStore, events, investigations, issues, knowledge, ledger, proposals
from app.store import audit as store_audit
from control.store import DEFAULT_ORG_ID
from secrets_store import InMemorySecretStore

ORG = DEFAULT_ORG_ID
OTHER_ORG = "00000000-0000-4000-8000-000000000099"
MARKER = b"customer-secret-MARKER-7dc391"


def cipher_with_key(key_byte: int = 0x31) -> EnvelopeCipher:
    return EnvelopeCipher(MemoryOrgKeyRepository(), LocalKekProvider(bytes([key_byte]) * 32))


def test_envelope_round_trip_and_secret_raw_column_has_no_plaintext():
    cipher = cipher_with_key()
    encrypted = cipher.encrypt(ORG, "secret", "record-1", MARKER)

    assert encrypted.ciphertext != MARKER
    assert MARKER not in encrypted.ciphertext
    assert cipher.decrypt(encrypted.key_id, ORG, "secret", "record-1", encrypted.ciphertext) == MARKER

    store = InMemorySecretStore(cipher)
    store.put(ORG, "00000000-0000-4000-8000-00000000a001", "read", MARKER)
    row = store.active_secret("00000000-0000-4000-8000-00000000a001", "read", org_id=ORG)
    assert row is not None
    assert MARKER not in row.ciphertext
    assert row.ciphertext != MARKER


def test_aes_256_gcm_nonce_is_unique_over_10000_record_encryptions():
    cipher = cipher_with_key()
    ciphertexts = [
        cipher.encrypt(ORG, "nonce-check", str(index), b"same plaintext").ciphertext
        for index in range(10_000)
    ]
    nonces = [value[:12] for value in ciphertexts]
    assert len(set(nonces)) == len(nonces)
    assert all(len(value) > 12 + 16 for value in ciphertexts)


def test_decrypting_with_wrong_org_purpose_or_record_aad_fails():
    cipher = cipher_with_key()
    encrypted = cipher.encrypt(ORG, "purpose", "record-1", MARKER)

    for org, purpose, record in (
        (OTHER_ORG, "purpose", "record-1"),
        (ORG, "other-purpose", "record-1"),
        (ORG, "purpose", "record-2"),
    ):
        with pytest.raises(CiphertextAuthenticationError):
            cipher.decrypt(encrypted.key_id, org, purpose, record, encrypted.ciphertext)


def test_decrypting_with_the_wrong_data_key_fails():
    plaintext = b"wrong key test plaintext"
    aad = b"aad"
    good_dek = os.urandom(32)
    wrong_dek = os.urandom(32)
    ciphertext = encrypt_bytes(good_dek, plaintext, aad)

    with pytest.raises(CiphertextAuthenticationError):
        from common.crypto import decrypt_bytes
        decrypt_bytes(wrong_dek, ciphertext, aad)


def test_kek_rotation_rewraps_data_keys_and_old_ciphertext_stays_readable():
    old_provider = LocalKekProvider(b"\x41" * 32)
    new_provider = LocalKekProvider(b"\x42" * 32)
    keys = MemoryOrgKeyRepository()
    cipher = EnvelopeCipher(keys, old_provider)
    store = InMemorySecretStore(cipher)
    connection = "00000000-0000-4000-8000-00000000a002"
    store.put(ORG, connection, "read", MARKER)
    before = store.active_secret(connection, "read", org_id=ORG)

    assert cipher.rewrap_org_keys(ORG, old_provider, new_provider) == 1
    cipher.provider = new_provider

    after = store.active_secret(connection, "read", org_id=ORG)
    assert store.get_for_use(after.id, "tool_server") == MARKER
    assert keys.rows[after.key_id]["kek_id"] == new_provider.kek_id
    assert after.ciphertext == before.ciphertext


def test_json_and_text_column_envelopes_round_trip_and_hide_plaintext():
    cipher = cipher_with_key()
    text = "customer text MARKER-embedded"
    payload = {"message": text, "nested": [1, True]}

    encrypted_text = encrypt_text_value(cipher, ORG, "knowledge_versions.body", "version-1", text)
    encrypted_json = encrypt_json_value(cipher, ORG, "events.data", "event-1", payload)

    assert is_encrypted_text(encrypted_text)
    assert is_encrypted_json(encrypted_json)
    assert text not in encrypted_text
    assert text not in str(encrypted_json)
    assert decrypt_text_value(cipher, ORG, "knowledge_versions.body", encrypted_text,
                              expected_record_id="version-1") == text
    assert decrypt_json_value(cipher, ORG, "events.data", encrypted_json,
                              expected_record_id="event-1") == payload

    with pytest.raises(CiphertextAuthenticationError):
        decrypt_text_value(cipher, OTHER_ORG, "knowledge_versions.body", encrypted_text,
                           expected_record_id="version-1")
    with pytest.raises(CiphertextAuthenticationError):
        decrypt_json_value(cipher, ORG, "events.data", encrypted_json, expected_record_id="other-event")


def test_plain_legacy_column_values_pass_through_for_cutover_reads():
    cipher = cipher_with_key()
    assert decrypt_text_value(cipher, ORG, "legacy", "plain text") == "plain text"
    assert decrypt_json_value(cipher, ORG, "legacy", {"plain": True}) == {"plain": True}


def test_customer_text_columns_store_envelopes_and_read_back_plaintext():
    """Store integration: raw memory rows carry envelope ciphertext, public reads return plaintext."""
    cipher = cipher_with_key()
    store = MemoryStore(cipher=cipher)
    marker = "customer-free-text-MARKER-91c7"
    inv = investigations.create_investigation(store, ORG, trigger_class="human", trigger_source="slack_mention",
                                              starter_id="U1", name=marker)
    raw_investigation = store.db.investigations[inv["id"]]
    assert is_encrypted_text(raw_investigation["name"])
    assert marker not in str(raw_investigation)
    assert inv["name"] == marker
    assert investigations.get_investigation(store, ORG, inv["id"])["name"] == marker

    proposal = proposals.create_proposal(
        store, ORG, proposal_id="prop-enc-1", investigation_id=inv["id"], slack_channel_id="C1", slack_ts="1.1",
        action="restart", target="orders-sync", params={"note": marker}, reason=marker,
    )
    raw_proposal = store.db.proposals[proposal["id"]]
    assert is_encrypted_json(raw_proposal["params"])
    assert is_encrypted_text(raw_proposal["reason"])
    assert marker not in str(raw_proposal)
    assert proposals.get_proposal(store, ORG, proposal["id"])["params"]["note"] == marker

    event = events.append_event(store, ORG, incident_id="inc-1", investigation_id=inv["id"],
                                type_="root_cause_posted", data={"detail": marker})
    raw_event = next(row for row in store.db.events if row["id"] == event["id"])
    assert is_encrypted_json(raw_event["data"])
    assert marker not in str(raw_event["data"])
    assert events.list_events(store, ORG, incident_id="inc-1")[0]["data"]["detail"] == marker

    entry = ledger.append_ledger_entry(store, ORG, inv["id"], "analysis", {"detail": marker})
    raw_entry = next(row for row in store.db.ledger_entries if row["id"] == entry["id"])
    assert is_encrypted_json(raw_entry["payload"])
    assert marker not in str(raw_entry["payload"])
    assert ledger.list_ledger_entries(store, ORG, inv["id"])[0]["payload"]["detail"] == marker

    evidence = ledger.add_evidence(store, ORG, inv["id"], source="loki", query_text=marker,
                                   result={"rows": [marker]})
    raw_evidence = store.db.evidence[evidence["id"]]
    assert is_encrypted_text(raw_evidence["query_text"])
    assert is_encrypted_json(raw_evidence["result"])
    assert marker not in str(raw_evidence)
    loaded_evidence = ledger.list_evidence_by_investigation(store, ORG, inv["id"])[0]
    assert loaded_evidence["query_text"] == marker
    assert loaded_evidence["result"]["rows"] == [marker]

    document = knowledge.put_document_version(
        store, ORG, path="runbooks/encrypted.md", body=f"# Runbook\n\n{marker}", title=marker,
    )
    raw_document = store.db.knowledge_documents[(ORG, "runbooks/encrypted.md")]
    raw_version = store.db.knowledge_versions[-1]
    assert is_encrypted_text(raw_document["title"])
    assert is_encrypted_text(raw_version["body"])
    assert marker not in str(raw_document)
    assert marker not in raw_version["body"]
    assert document["document"]["title"] == marker
    assert marker in knowledge.get_document_body(store, ORG, "runbooks/encrypted.md")

    issue = issues.create_issue(store, ORG, title=marker, component="orders-sync", root_cause_summary=marker)
    raw_issue = store.db.issues[issue["id"]]
    assert is_encrypted_text(raw_issue["title"])
    assert is_encrypted_text(raw_issue["root_cause_summary"])
    assert marker not in str(raw_issue)
    assert issues.get_issue(store, ORG, issue["id"])["root_cause_summary"] == marker

    audit_event = audit.from_legacy(ORG, "C1", "root_cause_posted", {"detail": marker, "message_ts": "1.2"})
    store_audit.insert_audit_events(store, [audit_event.__dict__])
    raw_audit = next(iter(store.db.audit_events.values()))
    assert is_encrypted_json(raw_audit["payload"])
    assert marker not in str(raw_audit)
    assert store_audit.list_audit_events(store, ORG)[0]["payload"]["message_ts"] == "1.2"
