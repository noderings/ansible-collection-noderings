# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

"""Domain registrar API calls and helpers shared by the domain modules (REST under /v1/registrar/)."""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import datetime
import re
import time

from ansible.module_utils.common.text.converters import to_text
from ansible_collections.noderings.cloud.plugins.module_utils.noderings import (
    NodeRingsError,
    TimeoutError_,
    Waiter,
    is_not_found,
    new_uuid,
    path_escape,
    snake,
    trim_enum,
)

DEFAULT_PORTAL_URL = "https://noderings.com"
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

# Order states after which nothing happens without the customer.
ORDER_DONE = frozenset(["completed", "partially_completed", "failed", "canceled", "expired"])
# Paid orders still being worked on: never order the same name again while one exists.
ORDER_OPEN = ["DOMAIN_ORDER_STATE_AWAITING_PAYMENT", "DOMAIN_ORDER_STATE_AUTHORIZED",
              "DOMAIN_ORDER_STATE_IN_REVIEW", "DOMAIN_ORDER_STATE_PROCESSING"]
# Domains in these states are gone from the organization.
DOMAIN_GONE = frozenset(["transferred_out", "deleted", "failed"])

DNSSEC_MODES = {"off": "DOMAIN_DNSSEC_MODE_OFF", "managed": "DOMAIN_DNSSEC_MODE_MANAGED", "custom": "DOMAIN_DNSSEC_MODE_CUSTOM"}
NS_NODERINGS = "DOMAIN_NS_MODE_NODERINGS"
NS_CUSTOM = "DOMAIN_NS_MODE_CUSTOM"
CONTACT_KINDS = {"individual": "DOMAIN_CONTACT_KIND_INDIVIDUAL", "organization": "DOMAIN_CONTACT_KIND_ORGANIZATION"}


def normalize_domain(name):
    return to_text(name or "").strip().lower().rstrip(".")


def normalize_ns(values):
    return sorted(set(normalize_domain(v) for v in values or [] if normalize_domain(v)))


def error_info(err):
    """The google.rpc.ErrorInfo reason and metadata of an API error ("", {} when none)."""
    if not isinstance(err, NodeRingsError):
        return "", {}
    for d in err.details:
        if isinstance(d, dict) and str(d.get("@type", "")).endswith("google.rpc.ErrorInfo"):
            return d.get("reason") or "", d.get("metadata") or {}
    return "", {}


def portal_checkout_url(order_id, base=DEFAULT_PORTAL_URL):
    return base.rstrip("/") + "/domains/checkout/" + order_id


def parse_time(value):
    """RFC 3339 timestamp from the API -> aware datetime, or None."""
    if not value:
        return None
    v = to_text(value).strip().replace("Z", "+00:00")
    if "." in v:
        head, rest = v.split(".", 1)
        tz = ""
        for sep in ("+", "-"):
            if sep in rest:
                frac, tz = rest.split(sep, 1)
                tz = sep + tz
                break
        else:
            frac = rest
        v = head + "." + (frac + "000000")[:6] + tz
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            return datetime.datetime.strptime(v.replace("+00:00", "+0000"), fmt)
        except ValueError:
            continue
    return None


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc)


class RegistrarClient(object):
    """Registrar endpoints on top of the shared NodeRingsClient transport."""

    def __init__(self, client):
        self.c = client

    @staticmethod
    def domain_path(name, *rest):
        return "/v1/registrar/domains/" + path_escape(normalize_domain(name)) + "".join(rest)

    @staticmethod
    def order_path(order_id, *rest):
        return "/v1/registrar/orders/" + path_escape(order_id) + "".join(rest)

    # -- search and catalog -------------------------------------------------------

    def check_domains(self, names):
        return self.c.request("POST", "/v1/registrar/check", body={"names": list(names)}, retry_unavailable=True).get("results") or []

    def list_tld_prices(self, featured_only=False):
        return self.c.list_all("/v1/registrar/tlds", "tlds", {"featuredOnly": featured_only or None})

    # -- registered domains ---------------------------------------------------------

    def list_domains(self, search=None):
        return self.c.list_paged("/v1/registrar/domains", "domains", {"search": search}, page_size=100)

    def get_domain(self, name):
        """The domain, or None when the organization does not hold it."""
        try:
            return self.c.get(self.domain_path(name))
        except NodeRingsError as e:
            if is_not_found(e):
                return None
            raise

    def list_domain_events(self, name, limit=50):
        return self.c.get(self.domain_path(name, "/events"), {"page": "0", "pageSize": str(limit)}).get("events") or []

    def set_nameservers(self, name, noderings_dns, nameservers=None):
        body = {"nsMode": NS_NODERINGS if noderings_dns else NS_CUSTOM, "nameservers": [] if noderings_dns else list(nameservers or [])}
        return self.c.request("PUT", self.domain_path(name, "/nameservers"), body=body)

    def set_auto_renew(self, name, auto_renew, mit_consent=False, payment_method_id=None):
        body = {"autoRenew": auto_renew, "mitConsent": bool(mit_consent)}
        if payment_method_id:
            body["paymentMethodId"] = payment_method_id
        return self.c.request("PUT", self.domain_path(name, "/auto-renew"), body=body)

    def set_transfer_lock(self, name, locked):
        return self.c.request("PUT", self.domain_path(name, "/lock"), body={"locked": locked})

    def set_privacy(self, name, enabled, idempotency_key=None):
        body = {"enabled": enabled}
        if idempotency_key:
            body["idempotencyKey"] = idempotency_key
        return self.c.request("PUT", self.domain_path(name, "/privacy"), body=body)

    def set_dnssec(self, name, mode, dnskeys=None):
        body = {"mode": DNSSEC_MODES[mode]}
        if dnskeys:
            body["dnskeys"] = dnskeys
        return self.c.request("PUT", self.domain_path(name, "/dnssec"), body=body)

    # -- orders ----------------------------------------------------------------------

    def create_order(self, items, idempotency_key, contact_id=None):
        body = {"items": items, "idempotencyKey": idempotency_key}
        if contact_id:
            body["contactId"] = contact_id
        return self.c.request("POST", "/v1/registrar/orders", body=body)

    def get_order(self, order_id):
        return self.c.get(self.order_path(order_id))

    def list_open_orders(self):
        return self.c.list_paged("/v1/registrar/orders", "orders", {"states": ORDER_OPEN}, page_size=100)

    def price_order(self, order_id, payment_method_id=None):
        body = {}
        if payment_method_id:
            body["paymentMethodId"] = payment_method_id
        return self.c.request("POST", self.order_path(order_id, "/price"), body=body)

    def checkout_order(self, order_id, payment_method_id, idempotency_key, accept_terms_version, mit_consent):
        body = {
            "paymentMethodId": payment_method_id,
            "idempotencyKey": idempotency_key,
            "acceptTermsVersion": accept_terms_version,
            "mitConsent": bool(mit_consent),
        }
        return self.c.request("POST", self.order_path(order_id, "/checkout"), body=body)

    def cancel_order(self, order_id, reason):
        return self.c.request("POST", self.order_path(order_id, "/cancel"), body={"reason": reason})

    def default_card_id(self):
        """ID of the organization's default card, or None."""
        methods = self.c.get("/v1/payment-methods", {"onlyDefault": True}).get("paymentMethods") or []
        for m in methods:
            if (m.get("type") or "").lower() == "card":
                return m.get("id")
        return None

    # -- contacts --------------------------------------------------------------------

    def list_contacts(self):
        return self.c.list_paged("/v1/registrar/contacts", "contacts", page_size=100)

    def get_contact(self, contact_id):
        return self.c.get("/v1/registrar/contacts/" + path_escape(contact_id))

    def create_contact(self, contact, tlds=None):
        return self.c.request("POST", "/v1/registrar/contacts", body={"contact": contact, "tlds": list(tlds or [])})

    def update_contact(self, contact_id, contact, tlds=None):
        return self.c.request("PUT", "/v1/registrar/contacts/" + path_escape(contact_id), body={"contact": contact, "tlds": list(tlds or [])})

    def delete_contact(self, contact_id):
        self.c.request("DELETE", "/v1/registrar/contacts/" + path_escape(contact_id))


# -- views -----------------------------------------------------------------------------

def contact_view(c):
    if not c:
        return {}
    out = snake(c)
    out["kind"] = trim_enum(c.get("kind"), "DOMAIN_CONTACT_KIND_")
    return out


def dnssec_view(d):
    d = d or {}
    out = snake(d)
    out["mode"] = trim_enum(d.get("mode"), "DOMAIN_DNSSEC_MODE_") or "off"
    out["status"] = trim_enum(d.get("status"), "DOMAIN_DNSSEC_STATUS_")
    return out


def domain_view(d):
    if not d:
        return {}
    out = snake(d)
    out["state"] = trim_enum(d.get("state"), "REGISTERED_DOMAIN_STATE_")
    out["ns_mode"] = trim_enum(d.get("nsMode"), "DOMAIN_NS_MODE_")
    out["dnssec"] = dnssec_view(d.get("dnssec"))
    for k, api in (("registrant", "registrant"), ("admin_contact", "adminContact"), ("tech_contact", "techContact")):
        if d.get(api):
            out[k] = contact_view(d.get(api))
    if isinstance(d.get("verification"), dict):
        out["verification"]["status"] = trim_enum(d["verification"].get("status"), "DOMAIN_VERIFICATION_STATUS_")
    return out


def order_view(o):
    if not o:
        return {}
    out = snake(o)
    out["state"] = trim_enum(o.get("state"), "DOMAIN_ORDER_STATE_")
    items = []
    for it, raw in zip(out.get("items") or [], o.get("items") or []):
        it["kind"] = trim_enum(raw.get("kind"), "DOMAIN_ORDER_ITEM_KIND_")
        it["state"] = trim_enum(raw.get("state"), "DOMAIN_ORDER_ITEM_STATE_")
        it["availability"] = trim_enum(raw.get("availability"), "DOMAIN_AVAILABILITY_")
        it["ns_mode"] = trim_enum(raw.get("nsMode"), "DOMAIN_NS_MODE_")
        items.append(it)
    out["items"] = items
    return out


def availability_view(r):
    out = snake(r or {})
    out["availability"] = trim_enum((r or {}).get("availability"), "DOMAIN_AVAILABILITY_")
    return out


# -- comparisons -----------------------------------------------------------------------

def dnskey_key(k):
    return (int(k.get("flags") or 0), int(k.get("protocol") or 0), int(k.get("algorithm") or 0),
            "".join(to_text(k.get("public_key") or k.get("publicKey") or "").split()))


def same_dnskeys(wanted, current):
    return sorted(dnskey_key(k) for k in wanted or []) == sorted(dnskey_key(k) for k in current or [])


def privacy_paid(d, now=None):
    until = parse_time((d or {}).get("whoisPrivacyPaidUntil"))
    return bool(until and until > (now or now_utc()))


def privacy_is(d, wanted, now=None):
    """Whether WHOIS privacy already matches wanted.

    Off is satisfied by a paid term that no longer renews: privacy ends at the end of the
    paid period and there is no refund, so there is nothing more to turn off.
    """
    on = bool(d.get("whoisPrivacy"))
    renews = bool(d.get("whoisPrivacyAutoRenew"))
    if wanted:
        return on and renews
    return not on or (privacy_paid(d, now) and not renews)


# -- purchases -------------------------------------------------------------------------

class Purchase(object):
    """Price, check consent, pay and wait for one domain order.

    Paid operations need the caller's explicit consent: accept_terms must equal the
    current Domain Registration Terms version, and mit_consent must be true whenever the
    order turns on automatic renewal charges. Cards that need 3-D Secure fail with a link
    to finish the purchase in the portal.
    """

    def __init__(self, nr, reg, accept_terms, mit_consent, payment_method_id=None, wait=True, wait_timeout=1800,
                 sleep=None):
        self.nr = nr
        self.reg = reg
        self.accept_terms = (accept_terms or "").strip()
        self.mit_consent = bool(mit_consent)
        self.payment_method_id = payment_method_id
        self.wait = wait
        self.wait_timeout = wait_timeout
        self._sleep = sleep or time.sleep
        self.warnings = []

    def fail(self, msg, order=None, **kwargs):
        if order:
            kwargs["order"] = order_view(order)
        self.nr.module.fail_json(msg=msg, **kwargs)

    def card(self):
        if self.payment_method_id:
            return self.payment_method_id
        pm = self.nr.call("reading the default payment method", self.reg.default_card_id)
        if not pm:
            self.fail("Domains are paid by card only, and this organization has no default card. "
                      "Add a card in the portal under Billing, or pass payment_method_id.")
        self.payment_method_id = pm
        return pm

    def cancel(self, order_id, reason):
        try:
            self.reg.cancel_order(order_id, reason)
        except Exception:  # best effort: an unpaid quote also expires on its own
            pass

    def pay(self, order):
        """Price and check out an order (state quoted). Returns the order after checkout and waiting."""
        oid = order["id"]
        pm = self.card()
        quote = self.nr.call("pricing domain order %s" % oid, self.reg.price_order, oid, pm) or {}
        terms = quote.get("termsVersion") or order.get("termsVersion") or ""
        terms_url = quote.get("termsUrl") or "/legal/domain-terms"
        if quote.get("taxRequiresAddress") or quote.get("billingCountryConfirmationRequired"):
            self.cancel(oid, "billing address needed")
            self.fail("Tax for this order needs a confirmed billing address. Set the billing address in the portal "
                      "under Billing, then run again. Nothing was charged.", quote=snake(quote))
        if self.accept_terms != terms:
            self.cancel(oid, "terms not accepted")
            self.fail("Paid domain operations need accept_terms set to the current Domain Registration Terms version "
                      "(%s, see %s). Read the terms, then set accept_terms: \"%s\". Nothing was charged."
                      % (terms, terms_url, terms), terms_version=terms, terms_url=terms_url)
        if quote.get("mitConsentRequired") and not self.mit_consent:
            self.cancel(oid, "renewal consent missing")
            self.fail("This order turns on automatic renewal charges to your card. Set mit_consent: true to allow them, "
                      "or set auto_renew: false. Nothing was charged.", mit_consent_text=quote.get("mitConsentText") or "")
        try:
            out = self.reg.checkout_order(oid, pm, new_uuid(), terms, self.mit_consent) or {}
        except NodeRingsError as e:
            reason, meta = error_info(e)
            if reason == "REQUIRES_PORTAL_VERIFICATION":
                link = meta.get("portal_url") or portal_checkout_url(oid)
                self.fail("The card needs 3-D Secure verification, which only works in a browser. Finish the purchase "
                          "in the portal: %s . Nothing was charged." % link, portal_url=link, order_id=oid)
            self.nr.fail("checking out domain order %s" % oid, e)
        order = out.get("order") or order
        if out.get("requiresAction"):
            link = portal_checkout_url(oid)
            self.fail("The card needs 3-D Secure verification. Finish the purchase in the portal: %s" % link,
                      order=order, portal_url=link)
        return self.wait_for(order)

    def wait_for(self, order):
        if not self.wait:
            return order
        oid = order["id"]
        holder = {"order": order}

        def check():
            o = self.nr.call("reading domain order %s" % oid, self.reg.get_order, oid) or holder["order"]
            holder["order"] = o
            st = trim_enum(o.get("state"), "DOMAIN_ORDER_STATE_")
            if st == "in_review":
                return True, o
            return st in ORDER_DONE, o

        try:
            order = Waiter(self.wait_timeout, interval=5, max_interval=30, sleep=self._sleep).wait("domain order %s" % oid, check)
        except TimeoutError_:
            self.warnings.append("Domain order %s is still %s after %ss; it keeps processing in the background."
                                 % (oid, trim_enum(holder["order"].get("state"), "DOMAIN_ORDER_STATE_"), self.wait_timeout))
            return holder["order"]
        st = trim_enum(order.get("state"), "DOMAIN_ORDER_STATE_")
        if st == "in_review":
            self.warnings.append("Domain order %s is in manual review (usually within 24 hours). The card is only "
                                 "authorized; it is charged if the order is approved." % oid)
        elif st in ("failed", "canceled", "expired"):
            self.fail("Domain order %s %s: %s" % (oid, st, order.get("failureMessage") or "no details"), order=order)
        elif st == "partially_completed":
            self.warnings.append("Domain order %s only partly completed; failed items were not charged." % oid)
        return order
