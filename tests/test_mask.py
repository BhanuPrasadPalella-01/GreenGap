import json

import pytest

from greengap.security.mask import Masker

SENSITIVE = [
    ('{"password": "hunter2x"}', "hunter2x"),
    (r"{\"token\": \"abc12345\"}", "abc12345"),
    ("Authorization: Bearer abcdef0123456789", "abcdef0123456789"),
    ("key AKIAIOSFODNN7EXAMPLE used", "AKIAIOSFODNN7EXAMPLE"),
    ("aws wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "wJalrXUtnFEMI"),
    ("postgres://svc:pw123@db:5432/x", "pw123"),
    ("mysql://root:p@ss@10.0.0.4/x", "p@ss"),
    ("redis://:onlypw@cache:6379", "onlypw"),
    ("-----BEGIN PRIVATE KEY-----\nMIIEabcdefghijklmnop\n-----END PRIVATE KEY-----", "MIIEabcdefghijklmnop"),
    ("dbPassword=Zx9 user=svc", "Zx9"),
    ("password: my secret phrase", "secret phrase"),
    ("opaque xK9mP2vL8qR4tW7yB3nZ5a here", "xK9mP2vL8qR4tW7yB3nZ5a"),
    ("mail a.b@example.com", "a.b@example.com"),
    ("call +91 98765 43210", "98765"),
    ("phone: 9876543210", "9876543210"),
    ("call (212) 555-0147", "555-0147"),
    ('"author": "Jane Doe"', "Jane"),
    ("deliver to 221B Baker Street", "Baker"),
    ("card 4111 1111 1111 1111", "4111"),
]

HARMLESS = [
    "10:02 ingest received=10000 written=9350 rejected=650",
    "2026-12-20T10:30:00.123Z job=load run_id=scheduled__2026-12-20T02:00:00+00:00",
    "tokens=500 max_tokens: 4096 next_page_token=null primary_key: shipment_id",
    "commit 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b",
    "epoch 1766200000123 bytes 9876543210",
    "at com.acme.scan.ShipmentScanDedupProcessor.process(Dedup.java:120)",
    "invalid token: expired at 02:10",
    "/usr/local/lib/python3.11/site-packages/google/cloud/bigquery/client.py",
    "403 for svc-export@proj.iam.gserviceaccount.com on 10.128.0.17:8080",
]


@pytest.mark.parametrize("text,secret", SENSITIVE)
def test_masks_sensitive_value(text, secret):
    assert secret not in Masker().mask(text)


@pytest.mark.parametrize("text", HARMLESS)
def test_keeps_evidence_readable(text):
    assert Masker().mask(text) == text


def test_placeholders_are_stable_and_masking_twice_changes_nothing():
    masker = Masker()
    once = masker.mask("a@x.com b@x.com a@x.com password=q1w2e3r4")
    assert once == "<EMAIL_1> <EMAIL_2> <EMAIL_1> password=<SECRET_1>"
    assert masker.mask(once) == once


def test_labelled_secret_is_masked_where_it_appears_unlabelled():
    masker = Masker()
    masker.learn(["login with hunter2xyz failed", "password=hunter2xyz"])
    assert masker.mask("login with hunter2xyz failed") == "login with <SECRET_1> failed"


def test_private_key_keeps_line_numbers():
    text = "a\n-----BEGIN RSA PRIVATE KEY-----\nMIIEabcdefghijklmnop\n-----END RSA PRIVATE KEY-----\nb"
    masked = Masker().mask(text).split("\n")
    assert len(masked) == 5 and masked[4] == "b"


def test_objects_are_masked_by_key():
    masked = Masker().mask_obj(
        {"dbPassword": 1234, "author": "Li", "rows": 650, "ok": True, "nested": [{"api_key": "k"}]}
    )
    assert masked == {
        "dbPassword": "<SECRET_1>",
        "author": "<NAME_1>",
        "rows": 650,
        "ok": True,
        "nested": [{"api_key": "<SECRET_2>"}],
    }
    assert "1234" not in json.dumps(masked)
