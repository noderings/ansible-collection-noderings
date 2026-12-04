# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import datetime

from ansible_collections.noderings.cloud.plugins.module_utils import registrar
from ansible_collections.noderings.cloud.plugins.module_utils.noderings import NodeRingsError

NOW = datetime.datetime(2026, 12, 3, tzinfo=datetime.timezone.utc)


def test_names_and_nameservers():
    assert registrar.normalize_domain(" Example.COM. ") == "example.com"
    assert registrar.normalize_ns(["NS2.example.net.", "ns1.example.net", "ns1.example.net."]) == ["ns1.example.net", "ns2.example.net"]


def test_parse_time():
    assert registrar.parse_time("2027-01-02T03:04:05Z").year == 2027
    assert registrar.parse_time("2027-01-02T03:04:05.123456789Z").microsecond == 123456
    assert registrar.parse_time("") is None


def test_privacy_state():
    paid = {"whoisPrivacy": True, "whoisPrivacyAutoRenew": False, "whoisPrivacyPaidUntil": "2027-01-01T00:00:00Z"}
    assert registrar.privacy_is(paid, False, NOW)
    assert not registrar.privacy_is(paid, True, NOW)
    assert registrar.privacy_is({"whoisPrivacy": False}, False, NOW)
    assert registrar.privacy_is({"whoisPrivacy": True, "whoisPrivacyAutoRenew": True}, True, NOW)
    assert registrar.privacy_paid(paid, NOW)
    assert not registrar.privacy_paid({"whoisPrivacyPaidUntil": "2026-01-01T00:00:00Z"}, NOW)


def test_dnskeys_compare_ignoring_whitespace():
    a = [{"flags": 257, "protocol": 3, "algorithm": 13, "public_key": "ab cd"}]
    b = [{"flags": 257, "protocol": 3, "algorithm": 13, "publicKey": "abcd"}]
    assert registrar.same_dnskeys(a, b)
    assert not registrar.same_dnskeys(a, [])


def test_error_info():
    info = {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "TERMS_NOT_ACCEPTED",
            "metadata": {"terms_version": "2026-12-03"}}
    err = NodeRingsError(400, 9, "x", [info])
    assert registrar.error_info(err) == ("TERMS_NOT_ACCEPTED", {"terms_version": "2026-12-03"})
    assert registrar.error_info(ValueError()) == ("", {})


def test_views():
    d = registrar.domain_view({"name": "example.com", "state": "REGISTERED_DOMAIN_STATE_ACTIVE", "nsMode": "DOMAIN_NS_MODE_CUSTOM",
                               "dnssec": {"mode": "DOMAIN_DNSSEC_MODE_MANAGED", "status": "DOMAIN_DNSSEC_STATUS_ACTIVE"}})
    assert d["state"] == "active" and d["ns_mode"] == "custom" and d["dnssec"] == {"mode": "managed", "status": "active"}
    o = registrar.order_view({"state": "DOMAIN_ORDER_STATE_COMPLETED", "items": [{"kind": "DOMAIN_ORDER_ITEM_KIND_REGISTER"}]})
    assert o["state"] == "completed" and o["items"][0]["kind"] == "register"
