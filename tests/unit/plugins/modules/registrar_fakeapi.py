# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function

__metaclass__ = type


TERMS = "2026-12-03"
ORDER_ID = "0d0e0f10-1111-2222-3333-444455556666"
CONTACT_ID = "6a1f0c3e-2222-4c4c-8a8a-123456789abc"
CARD_ID = "9b8a7c6d-1111-2222-3333-444455556666"


def domain(name, **extra):
    d = dict(id="dom-1", name=name, tld=name.split(".", 1)[1], state="REGISTERED_DOMAIN_STATE_ACTIVE", autoRenew=True,
             transferLock=True, whoisPrivacy=False, whoisPrivacyAutoRenew=False, privacyAllowed=True,
             nsMode="DOMAIN_NS_MODE_NODERINGS", nameservers=["ns1.nrings.io", "ns2.nrings.io"],
             dnssec={"mode": "DOMAIN_DNSSEC_MODE_OFF", "allowed": True}, registrarName="Openprovider")
    d.update(extra)
    return d


def registrar_api(api, availability="DOMAIN_AVAILABILITY_AVAILABLE", requires_action=False, portal_error=False,
                  order_end="DOMAIN_ORDER_STATE_COMPLETED", mit_required=True, card=True):
    state = {"domains": {}, "orders": {}, "contacts": {}, "checkouts": [], "canceled": []}

    @api.route("POST", "/v1/registrar/check")
    def check(q, b):
        return 200, {"results": [{"name": n, "tld": n.split(".", 1)[1], "availability": availability, "currency": "USD",
                                  "firstYearPrice": "12.10", "renewalPrice": "12.10", "privacyPrice": "2.99",
                                  "privacyAllowed": True, "dnssecAllowed": True, "minYears": 1, "maxYears": 10}
                                 for n in b["names"]]}

    @api.route("GET", "/v1/registrar/tlds")
    def tlds(q, b):
        return 200, {"tlds": [{"tld": "com", "currency": "USD", "registerPrice": "12.10", "featured": True}]}

    @api.route("GET", "/v1/registrar/domains")
    def lst(q, b):
        return 200, {"domains": list(state["domains"].values()), "totalCount": len(state["domains"])}

    @api.route("GET", "/v1/registrar/domains/([^/]+)")
    def get(q, b, name):
        if name not in state["domains"]:
            return 404, {"code": 5, "message": "Domain not found."}
        return 200, state["domains"][name]

    @api.route("GET", "/v1/registrar/domains/([^/]+)/events")
    def events(q, b, name):
        return 200, {"events": [{"id": "e1", "kind": "DOMAIN_EVENT_KIND_REGISTERED", "summary": "Registered"}]}

    @api.route("PUT", "/v1/registrar/domains/([^/]+)/nameservers")
    def ns(q, b, name):
        d = state["domains"][name]
        d["nsMode"] = b["nsMode"]
        d["nameservers"] = b["nameservers"] or ["ns1.nrings.io", "ns2.nrings.io"]
        return 200, d

    @api.route("PUT", "/v1/registrar/domains/([^/]+)/auto-renew")
    def renew(q, b, name):
        if b["autoRenew"] and not b["mitConsent"]:
            return 400, {"code": 9, "message": "consent"}
        state["domains"][name]["autoRenew"] = b["autoRenew"]
        return 200, state["domains"][name]

    @api.route("PUT", "/v1/registrar/domains/([^/]+)/lock")
    def lock(q, b, name):
        if not b["locked"]:
            return 400, {"code": 9, "message": "Sign in again to unlock this domain.",
                         "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "REAUTH_REQUIRED"}]}
        state["domains"][name]["transferLock"] = True
        return 200, state["domains"][name]

    @api.route("PUT", "/v1/registrar/domains/([^/]+)/privacy")
    def privacy(q, b, name):
        d = state["domains"][name]
        if b["enabled"] and not d.get("whoisPrivacyPaidUntil"):
            if not b.get("idempotencyKey"):
                return 400, {"code": 9, "message": "WHOIS privacy is a paid add-on."}
            o = dict(id=ORDER_ID, state="DOMAIN_ORDER_STATE_QUOTED", termsVersion=TERMS,
                     items=[{"kind": "DOMAIN_ORDER_ITEM_KIND_PRIVACY", "domainName": name}])
            state["orders"][ORDER_ID] = o
            return 200, {"domain": d, "orderId": ORDER_ID}
        d["whoisPrivacy"] = b["enabled"]
        d["whoisPrivacyAutoRenew"] = b["enabled"]
        return 200, {"domain": d}

    @api.route("PUT", "/v1/registrar/domains/([^/]+)/dnssec")
    def dnssec(q, b, name):
        state["domains"][name]["dnssec"] = {"mode": b["mode"], "dnskeys": b.get("dnskeys") or [], "allowed": True}
        return 200, state["domains"][name]

    @api.route("GET", "/v1/payment-methods")
    def pms(q, b):
        return 200, {"paymentMethods": [{"id": CARD_ID, "type": "card", "isDefault": True}] if card else []}

    @api.route("GET", "/v1/registrar/orders")
    def orders(q, b):
        return 200, {"orders": [o for o in state["orders"].values() if o["state"] in (q.get("states") or [])],
                     "totalCount": len(state["orders"])}

    @api.route("POST", "/v1/registrar/orders")
    def create(q, b):
        assert b["idempotencyKey"]
        items = [dict(it, availability=availability, state="DOMAIN_ORDER_ITEM_STATE_PENDING") for it in b["items"]]
        o = dict(id=ORDER_ID, state="DOMAIN_ORDER_STATE_QUOTED", termsVersion=TERMS, items=items, total="12.10",
                 contactId=b.get("contactId", ""))
        state["orders"][ORDER_ID] = o
        return 200, o

    @api.route("GET", "/v1/registrar/orders/([^/]+)")
    def get_order(q, b, oid):
        return 200, state["orders"][oid]

    @api.route("POST", "/v1/registrar/orders/([^/]+)/price")
    def price(q, b, oid):
        # Like the API: only registrations and transfers that renew automatically need renewal consent.
        renews = any(it.get("kind") == "DOMAIN_ORDER_ITEM_KIND_REGISTER" and it.get("autoRenew", True)
                     for it in state["orders"][oid]["items"])
        return 200, {"orderId": oid, "termsVersion": TERMS, "termsUrl": "/legal/domain-terms", "total": "12.10",
                     "mitConsentRequired": mit_required and renews}

    @api.route("POST", "/v1/registrar/orders/([^/]+)/cancel")
    def cancel(q, b, oid):
        state["orders"][oid]["state"] = "DOMAIN_ORDER_STATE_CANCELED"
        state["canceled"].append(oid)
        return 200, state["orders"][oid]

    @api.route("POST", "/v1/registrar/orders/([^/]+)/checkout")
    def checkout(q, b, oid):
        state["checkouts"].append(b)
        o = state["orders"][oid]
        if portal_error:
            return 400, {"code": 9, "message": "This card needs verification.",
                         "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "REQUIRES_PORTAL_VERIFICATION",
                                      "metadata": {"portal_url": "https://noderings.com/domains/checkout/" + oid}}]}
        if requires_action:
            o["state"] = "DOMAIN_ORDER_STATE_AWAITING_PAYMENT"
            return 200, {"order": o, "requiresAction": True}
        o["state"] = order_end
        for it in o["items"]:
            name = it["domainName"]
            if it["kind"] == "DOMAIN_ORDER_ITEM_KIND_PRIVACY":
                d = state["domains"][name]
                d.update(whoisPrivacy=True, whoisPrivacyAutoRenew=True, whoisPrivacyPaidUntil="2099-01-01T00:00:00Z")
            elif order_end == "DOMAIN_ORDER_STATE_COMPLETED":
                state["domains"][name] = domain(
                    name, autoRenew=it.get("autoRenew", True), whoisPrivacy=bool(it.get("whoisPrivacy")),
                    whoisPrivacyAutoRenew=bool(it.get("whoisPrivacy")),
                    nsMode=it.get("nsMode"), nameservers=it.get("nameservers") or ["ns1.nrings.io", "ns2.nrings.io"])
        if order_end == "DOMAIN_ORDER_STATE_FAILED":
            o["failureMessage"] = "The registry refused the name."
        return 200, {"order": o, "state": o["state"]}

    @api.route("GET", "/v1/registrar/contacts")
    def contacts(q, b):
        return 200, {"contacts": list(state["contacts"].values()), "totalCount": len(state["contacts"])}

    @api.route("POST", "/v1/registrar/contacts")
    def mkcontact(q, b):
        c = dict(b["contact"], id=CONTACT_ID, domainCount=0)
        state["contacts"][CONTACT_ID] = c
        return 200, c

    @api.route("PUT", "/v1/registrar/contacts/([^/]+)")
    def updcontact(q, b, cid):
        old = state["contacts"][cid]
        c = dict(old, **b["contact"])
        state["contacts"][cid] = c
        changed = old.get("email") != c.get("email") and old.get("domainCount")
        return 200, {"contact": c, "registrantChangeRequired": bool(changed), "affectedDomains": ["example.com"] if changed else []}

    @api.route("DELETE", "/v1/registrar/contacts/([^/]+)")
    def rmcontact(q, b, cid):
        state["contacts"].pop(cid)
        return 200, {}

    return state


REGISTER = dict(name="example.com", accept_terms=TERMS, mit_consent=True, wait_timeout=60)
