# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from ansible_collections.noderings.cloud.plugins.modules import domain
from ansible_collections.noderings.cloud.tests.unit.plugins.modules.registrar_fakeapi import (
    CARD_ID,
    ORDER_ID,
    REGISTER,
    TERMS,
    domain as fake_domain,
    registrar_api,
)


def order_writes(api):
    """Writes other than the read-only availability check."""
    return [w for w in api.writes() if w != ("POST", "/v1/registrar/check")]


def paid_writes(api):
    return [p for m, p in api.writes() if p.endswith("/checkout")]


def test_register_then_idempotent(api, run):
    state = registrar_api(api)
    r = run(domain, dict(REGISTER, privacy=True))
    assert r["changed"] and not r.get("failed"), r
    assert r["order"]["state"] == "completed"
    assert r["domain"]["name"] == "example.com" and r["domain"]["whois_privacy"]
    co = state["checkouts"][0]
    assert co["acceptTermsVersion"] == TERMS and co["mitConsent"] is True and co["paymentMethodId"] == CARD_ID
    item = state["orders"][ORDER_ID]["items"][0]
    assert item["kind"] == "DOMAIN_ORDER_ITEM_KIND_REGISTER" and item["years"] == 1 and item["nsMode"] == "DOMAIN_NS_MODE_NODERINGS"
    again = run(domain, dict(REGISTER, privacy=True))
    assert not again["changed"], again
    assert len(state["checkouts"]) == 1


def test_register_needs_terms(api, run):
    registrar_api(api)
    r = run(domain, dict(name="example.com", mit_consent=True))
    assert r["failed"] and "accept_terms" in r["msg"] and "Nothing was charged" in r["msg"]
    assert order_writes(api) == []


def test_register_with_old_terms_cancels_the_quote(api, run):
    state = registrar_api(api)
    r = run(domain, dict(REGISTER, accept_terms="2025-01-01"))
    assert r["failed"] and TERMS in r["msg"] and r["terms_version"] == TERMS
    assert state["canceled"] == [ORDER_ID]
    assert paid_writes(api) == []


def test_register_needs_renewal_consent(api, run):
    registrar_api(api)
    r = run(domain, dict(REGISTER, mit_consent=False))
    assert r["failed"] and "mit_consent" in r["msg"]
    assert order_writes(api) == []


def test_register_without_auto_renew_needs_no_renewal_consent(api, run):
    state = registrar_api(api, mit_required=False)
    r = run(domain, dict(REGISTER, mit_consent=False, auto_renew=False))
    assert r["changed"] and not r.get("failed"), r
    assert state["checkouts"][0]["mitConsent"] is False
    assert state["orders"][ORDER_ID]["items"][0]["autoRenew"] is False


def test_check_mode_orders_nothing(api, run):
    registrar_api(api)
    r = run(domain, REGISTER, check_mode=True)
    assert r["changed"] and r["availability"]["first_year_price"] == "12.10"
    assert api.writes() == [("POST", "/v1/registrar/check")]


def test_taken_name_fails(api, run):
    registrar_api(api, availability="DOMAIN_AVAILABILITY_TAKEN")
    r = run(domain, REGISTER)
    assert r["failed"] and "transfer" in r["msg"]
    assert paid_writes(api) == []


def test_three_d_secure_points_to_the_portal(api, run):
    registrar_api(api, portal_error=True)
    r = run(domain, REGISTER)
    assert r["failed"] and r["portal_url"].endswith("/domains/checkout/" + ORDER_ID)
    assert "Nothing was charged" in r["msg"]


def test_requires_action_points_to_the_portal(api, run):
    registrar_api(api, requires_action=True)
    r = run(domain, REGISTER)
    assert r["failed"] and "/domains/checkout/" + ORDER_ID in r["msg"]


def test_failed_registration_is_reported(api, run):
    registrar_api(api, order_end="DOMAIN_ORDER_STATE_FAILED")
    r = run(domain, REGISTER)
    assert r["failed"] and "refused" in r["msg"]


def test_no_card(api, run):
    registrar_api(api, card=False)
    r = run(domain, REGISTER)
    assert r["failed"] and "card" in r["msg"]


def test_open_order_is_not_placed_again(api, run):
    state = registrar_api(api)
    state["orders"][ORDER_ID] = dict(id=ORDER_ID, state="DOMAIN_ORDER_STATE_PROCESSING", items=[{"domainName": "example.com"}])
    r = run(domain, dict(REGISTER, wait=False))
    assert r["changed"] and not r.get("failed"), r
    assert not any(p == "/v1/registrar/orders" for m, p in api.writes())


def test_settings_on_an_existing_domain(api, run):
    state = registrar_api(api)
    state["domains"]["example.com"] = fake_domain("example.com")
    args = dict(name="example.com", nameservers=["NS1.example.net.", "ns2.example.net"], dnssec="custom",
                dnssec_keys=[{"algorithm": 13, "public_key": "abc def"}])
    r = run(domain, args, check_mode=True)
    assert r["changed"] and api.writes() == []
    r = run(domain, args)
    assert r["changed"] and r["domain"]["ns_mode"] == "custom" and r["domain"]["dnssec"]["mode"] == "custom"
    assert state["domains"]["example.com"]["dnssec"]["dnskeys"][0]["publicKey"] == "abcdef"
    assert not run(domain, args)["changed"]
    r = run(domain, dict(name="example.com", use_noderings_dns=True, dnssec="off"))
    assert r["changed"] and r["domain"]["ns_mode"] == "noderings"


def test_auto_renew_on_needs_consent(api, run):
    state = registrar_api(api)
    state["domains"]["example.com"] = fake_domain("example.com", autoRenew=False)
    r = run(domain, dict(name="example.com", auto_renew=True))
    assert r["failed"] and "mit_consent" in r["msg"]
    r = run(domain, dict(name="example.com", auto_renew=True, mit_consent=True))
    assert r["changed"] and state["domains"]["example.com"]["autoRenew"]


def test_unlock_explains_step_up(api, run):
    state = registrar_api(api)
    state["domains"]["example.com"] = fake_domain("example.com")
    r = run(domain, dict(name="example.com", transfer_lock=False))
    assert r["failed"] and "portal" in r["msg"] and r["reason"] == "REAUTH_REQUIRED"


def test_privacy_is_a_paid_add_on(api, run):
    state = registrar_api(api)
    state["domains"]["example.com"] = fake_domain("example.com")
    r = run(domain, dict(name="example.com", privacy=True))
    assert r["failed"] and "accept_terms" in r["msg"]
    r = run(domain, dict(name="example.com", privacy=True, accept_terms=TERMS))
    assert r["changed"] and not r.get("failed"), r
    assert r["order"]["items"][0]["kind"] == "privacy" and r["domain"]["whois_privacy"]
    assert not run(domain, dict(name="example.com", privacy=True))["changed"]


def test_absent_turns_auto_renew_off_and_never_deletes(api, run):
    state = registrar_api(api)
    state["domains"]["example.com"] = fake_domain("example.com")
    r = run(domain, dict(name="example.com", state="absent"))
    assert r["changed"] and r["domain"]["auto_renew"] is False
    assert "example.com" in state["domains"]
    assert not any(m == "DELETE" for m, p in api.writes())
    assert not run(domain, dict(name="example.com", state="absent"))["changed"]
    assert not run(domain, dict(name="other.com", state="absent"))["changed"]
