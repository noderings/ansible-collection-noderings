#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: domain
short_description: Register and manage domain names with NodeRings
version_added: 0.3.0
description:
  - Registers a domain name through NodeRings and keeps its nameservers, auto-renew, transfer lock,
    WHOIS privacy and DNSSEC as configured.
  - B(Registering a domain charges your card.) Domains are paid by card only (account credit and coupons never apply).
    The module charges the organization's default card unless O(payment_method_id) is set.
  - Paid operations (registering, and turning on WHOIS privacy that has not been paid for) need your explicit consent
    in O(accept_terms) and, when automatic renewal is on, O(mit_consent). Without them the module fails before anything is charged.
  - Cards that need 3-D Secure verification cannot be confirmed from Ansible. The module then fails with a link
    to finish the purchase in the portal; nothing is charged until you do.
  - O(state=absent) does B(not) delete the domain. It turns auto-renew off, so the domain expires at the end of its
    registration period. Delete a domain early in the portal (that needs an emailed code).
  - Transferring a domain in or out (auth codes) is not supported by this module; use the portal.
  - Check prices first with M(noderings.cloud.domain_info).
author:
  - Shaygun (@shaygun)
extends_documentation_fragment:
  - noderings.cloud.noderings
  - noderings.cloud.attributes
  - noderings.cloud.noderings.wait
attributes:
  check_mode:
    support: full
    details:
      - In check mode the module checks availability and the price of a new registration, but places no order.
  diff_mode:
    support: full
options:
  name:
    description:
      - The domain, for example C(example.com). A trailing dot and upper case are ignored.
    type: str
    required: true
  state:
    description:
      - V(present) registers the domain if the organization does not hold it yet, and applies the settings below.
      - V(absent) turns auto-renew off so the domain expires at the end of its term. It never deletes the domain
        and never charges anything.
    type: str
    choices: [present, absent]
    default: present
  years:
    description:
      - Registration period in years when the domain is registered. Ignored for domains you already hold
        (renewals follow O(auto_renew)).
    type: int
    default: 1
  contact:
    description:
      - Registrant contact for a new registration, by ID or label (see M(noderings.cloud.domain_contact)).
      - Defaults to the organization's default contact.
    type: str
  nameservers:
    description:
      - Use these nameservers (2 to 13 host names) instead of NodeRings DNS. Mutually exclusive with O(use_noderings_dns).
    type: list
    elements: str
  use_noderings_dns:
    description:
      - V(true) points the domain at NodeRings DNS (the zone is created for you on registration).
      - New registrations use NodeRings DNS unless O(nameservers) is set.
    type: bool
  auto_renew:
    description:
      - Renew the domain automatically, charging the card 25 days before the renewal deadline
        (with reminder emails 30 and 7 days before the charge).
      - Turning it on needs O(mit_consent=true). New registrations renew automatically unless this is V(false).
    type: bool
  transfer_lock:
    description:
      - Keep the registry transfer lock on. Unlocking needs a fresh sign-in (step-up re-authentication), so it
        usually has to be done in the portal; the module then fails with that hint.
    type: bool
  privacy:
    description:
      - WHOIS privacy, a paid add-on per year where the TLD supports it.
      - Turning it on for a period that is not paid yet places a paid order (needs O(accept_terms)).
      - V(false) stops it from renewing; a paid period runs to its end (no refund).
    type: bool
  dnssec:
    description:
      - V(managed) signs the zone on NodeRings DNS and publishes the DS at the registry for you.
      - V(custom) publishes your own keys from O(dnssec_keys) (for custom nameservers).
      - V(off) removes DNSSEC.
    type: str
    choices: ["off", managed, custom]
  dnssec_keys:
    description:
      - DNSKEY records to publish with O(dnssec=custom).
    type: list
    elements: dict
    suboptions:
      flags:
        description: Key flags, 257 for a key-signing key.
        type: int
        default: 257
      protocol:
        description: Protocol, always 3.
        type: int
        default: 3
      algorithm:
        description: Algorithm number, for example 13 (ECDSAP256SHA256).
        type: int
        required: true
      public_key:
        description: Base64 public key.
        type: str
        required: true
  payment_method_id:
    description:
      - Card to charge for paid operations and renewals. Defaults to the organization's default card.
    type: str
  accept_terms:
    description:
      - The version of the NodeRings Domain Registration Terms you accept, for example C(2026-12-03).
        Required for paid operations, and must equal the current version.
      - If it does not, the module fails, tells you the current version and where to read it, and charges nothing.
    type: str
  mit_consent:
    description:
      - Allow NodeRings to charge the card for future renewals without you being present (merchant-initiated charges).
      - Required to register a domain with auto-renew on (the default) and to turn O(auto_renew) on.
    type: bool
    default: false
notes:
  - Registering can take from seconds to a few hours for some registries. With O(wait=true) the module waits up to
    O(wait_timeout) and then returns with a warning; the order keeps processing and a later run picks it up instead of ordering again.
  - Some TLDs need extra contact data or residency. The order fails before any charge if the contact does not qualify.
seealso:
  - module: noderings.cloud.domain_info
  - module: noderings.cloud.domain_contact
  - module: noderings.cloud.dns_zone
"""

EXAMPLES = r"""
- name: Register example.com on NodeRings DNS with DNSSEC
  noderings.cloud.domain:
    name: example.com
    years: 1
    contact: Main contact
    dnssec: managed
    privacy: true
    accept_terms: "2026-12-03"
    mit_consent: true
  register: reg

- name: Point a domain at other nameservers and lock it
  noderings.cloud.domain:
    name: example.org
    nameservers: [ns1.example.net, ns2.example.net]
    transfer_lock: true

- name: Let a domain expire at the end of its term (turns auto-renew off; does not delete it)
  noderings.cloud.domain:
    name: old-example.com
    state: absent
"""

RETURN = r"""
domain:
  description: The domain after the run. Empty when it is not registered (for example in check mode before a registration).
  returned: always
  type: dict
  sample:
    name: example.com
    state: active
    expires_at: "2027-12-03T10:00:00Z"
    renew_by: "2027-11-30T10:00:00Z"
    auto_renew: true
    transfer_lock: true
    whois_privacy: true
    ns_mode: noderings
    nameservers: [ns1.nrings.io, ns2.nrings.io]
    dnssec:
      mode: managed
      status: active
    registrar_name: Hosting Concepts B.V. d/b/a Openprovider
order:
  description: The order placed in this run (registration or WHOIS privacy).
  returned: when an order was placed
  type: dict
availability:
  description: Availability and prices of the name. Returned when the domain is not held yet.
  returned: when the domain would be registered
  type: dict
  sample:
    name: example.com
    availability: available
    currency: USD
    first_year_price: "12.10"
    renewal_price: "12.10"
    privacy_price: "2.99"
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.noderings.cloud.plugins.module_utils.noderings import (
    NodeRingsError,
    NodeRingsModule,
    new_uuid,
    noderings_argument_spec,
    trim_enum,
)
from ansible_collections.noderings.cloud.plugins.module_utils.registrar import (
    DOMAIN_GONE,
    UUID_RE,
    Purchase,
    RegistrarClient,
    availability_view,
    domain_view,
    error_info,
    normalize_domain,
    normalize_ns,
    order_view,
    privacy_is,
    privacy_paid,
    same_dnskeys,
)


def api_keys(keys):
    return [{"flags": k["flags"], "protocol": k["protocol"], "algorithm": k["algorithm"], "publicKey": "".join(k["public_key"].split())}
            for k in keys or []]


def resolve_contact(nr, reg, ref):
    if not ref:
        return None
    contacts = nr.call("listing domain contacts", reg.list_contacts)
    for c in contacts:
        if c.get("id") == ref:
            return ref
    matches = [c for c in contacts if (c.get("label") or "") == ref]
    if len(matches) > 1:
        nr.module.fail_json(msg="%d domain contacts are labelled %s; pass the contact ID" % (len(matches), ref))
    if not matches:
        if UUID_RE.match(ref):
            return ref
        nr.module.fail_json(msg="no domain contact has the ID or label %s; create it with noderings.cloud.domain_contact" % ref)
    return matches[0]["id"]


def open_order_for(nr, reg, name):
    for o in nr.call("listing domain orders", reg.list_open_orders) or []:
        for it in o.get("items") or []:
            if normalize_domain(it.get("domainName")) == name:
                return o
    return None


def register(module, nr, reg, name, purchase):
    p = module.params
    results = nr.call("checking availability of %s" % name, reg.check_domains, [name]) or [{}]
    avail = results[0]
    status = trim_enum(avail.get("availability"), "DOMAIN_AVAILABILITY_")
    out = dict(availability=availability_view(avail))
    if status != "available":
        why = avail.get("reason") or status or "unknown"
        if status == "taken":
            why += ". It is registered elsewhere; transfer it in from the portal if you own it"
        module.fail_json(msg="%s cannot be registered: %s." % (name, why), **out)
    years = p["years"]
    lo, hi = int(avail.get("minYears") or 1), int(avail.get("maxYears") or 10)
    if not lo <= years <= hi:
        module.fail_json(msg=".%s registrations run %d to %d years" % (avail.get("tld") or "", lo, hi), **out)
    if p["privacy"] and avail.get("privacyAllowed") is False:
        module.fail_json(msg="WHOIS privacy is not available for .%s domains" % (avail.get("tld") or ""), **out)
    if p["dnssec"] in ("managed", "custom") and avail.get("dnssecAllowed") is False:
        module.fail_json(msg="DNSSEC is not available for .%s domains" % (avail.get("tld") or ""), **out)
    if not (p["accept_terms"] or "").strip():
        module.fail_json(msg="Registering %s charges your card. Set accept_terms to the current Domain Registration Terms "
                             "version to confirm (the error after a wrong value names it). Nothing was charged." % name, **out)
    if p["auto_renew"] is not False and not p["mit_consent"]:
        module.fail_json(msg="New domains renew automatically by charging your card. Set mit_consent: true to allow that, "
                             "or auto_renew: false. Nothing was charged.", **out)

    if module.check_mode:
        module.exit_json(changed=True, domain={}, diff=dict(before={}, after=dict(name=name, state="registering")), **out)

    pending = open_order_for(nr, reg, name)
    if pending:
        order = purchase.wait_for(pending)
    else:
        item = {"kind": "DOMAIN_ORDER_ITEM_KIND_REGISTER", "domainName": name, "years": years}
        if p["privacy"] is not None:
            item["whoisPrivacy"] = p["privacy"]
        if p["auto_renew"] is not None:
            item["autoRenew"] = p["auto_renew"]
        if p["dnssec"] in ("managed", "off"):
            item["dnssec"] = p["dnssec"] == "managed"
        if p["nameservers"]:
            item["nsMode"] = "DOMAIN_NS_MODE_CUSTOM"
            item["nameservers"] = p["nameservers"]
        else:
            item["nsMode"] = "DOMAIN_NS_MODE_NODERINGS"
        contact_id = resolve_contact(nr, reg, p["contact"])
        order = nr.call("creating a domain order for %s" % name, reg.create_order, [item], new_uuid(), contact_id)
        bad = [it for it in order.get("items") or [] if trim_enum(it.get("availability"), "DOMAIN_AVAILABILITY_") not in ("", "available")]
        if bad:
            purchase.cancel(order["id"], "not available")
            module.fail_json(msg="%s cannot be registered: %s. Nothing was charged." % (name, bad[0].get("unavailableReason") or "not available"),
                             order=order_view(order))
        order = purchase.pay(order)
    out["order"] = order_view(order)
    return out


def main():
    argument_spec = noderings_argument_spec()
    argument_spec.update(
        name=dict(type="str", required=True),
        state=dict(type="str", default="present", choices=["present", "absent"]),
        years=dict(type="int", default=1),
        contact=dict(type="str"),
        nameservers=dict(type="list", elements="str"),
        use_noderings_dns=dict(type="bool"),
        auto_renew=dict(type="bool"),
        transfer_lock=dict(type="bool"),
        privacy=dict(type="bool"),
        dnssec=dict(type="str", choices=["off", "managed", "custom"]),
        dnssec_keys=dict(type="list", elements="dict", no_log=False, options=dict(
            flags=dict(type="int", default=257),
            protocol=dict(type="int", default=3),
            algorithm=dict(type="int", required=True),
            public_key=dict(type="str", required=True, no_log=False),
        )),
        payment_method_id=dict(type="str"),
        accept_terms=dict(type="str"),
        mit_consent=dict(type="bool", default=False),
        wait=dict(type="bool", default=True),
        wait_timeout=dict(type="int", default=1800),
    )
    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
        mutually_exclusive=[("nameservers", "use_noderings_dns")],
        required_if=[("dnssec", "custom", ("dnssec_keys",))],
    )
    p = module.params
    if p["use_noderings_dns"] is False:
        module.fail_json(msg="use_noderings_dns: false needs nameservers; set nameservers instead")
    if p["nameservers"] is not None and not 2 <= len(normalize_ns(p["nameservers"])) <= 13:
        module.fail_json(msg="nameservers takes 2 to 13 distinct host names")
    if p["dnssec"] == "managed" and p["nameservers"]:
        module.fail_json(msg="dnssec: managed needs NodeRings DNS; with your own nameservers use dnssec: custom")

    nr = NodeRingsModule(module)
    reg = RegistrarClient(nr.client)
    name = normalize_domain(p["name"])
    purchase = Purchase(nr, reg, p["accept_terms"], p["mit_consent"], p["payment_method_id"], p["wait"], p["wait_timeout"])

    def finish(**kwargs):
        for w in purchase.warnings:
            module.warn(w)
        module.exit_json(**kwargs)

    d = nr.call("reading domain %s" % name, reg.get_domain, name)
    if d and trim_enum(d.get("state"), "REGISTERED_DOMAIN_STATE_") in DOMAIN_GONE:
        d = None
    before = domain_view(d)
    result = {}
    changed = False

    if p["state"] == "absent":
        if d and d.get("autoRenew"):
            changed = True
            if not module.check_mode:
                d = nr.call("turning auto-renew off for %s" % name, reg.set_auto_renew, name, False) or d
        after = domain_view(d)
        if module.check_mode and changed:
            after = dict(after, auto_renew=False)
        module.exit_json(changed=changed, domain=after, diff=dict(before=before, after=after))

    if not d:
        result = register(module, nr, reg, name, purchase)
        changed = True
        d = nr.call("reading domain %s" % name, reg.get_domain, name)
        if not d:
            # Still registering at the registry (REQ); the settings were part of the order.
            finish(changed=True, domain={}, diff=dict(before={}, after=dict(name=name)), **result)
        if result["order"].get("state") not in ("completed", "partially_completed"):
            finish(changed=True, domain=domain_view(d), diff=dict(before={}, after=domain_view(d)), **result)

    planned = dict(domain_view(d))

    def apply(what, func, *args):
        if module.check_mode:
            return
        try:
            out = func(*args)
        except NodeRingsError as e:
            reason, meta = error_info(e)
            hint = ""
            if reason == "REAUTH_REQUIRED":
                hint = " This change needs a fresh sign-in; make it in the portal."
            elif reason == "TRANSFER_LOCK_ACTIVE":
                hint = " The registry keeps the lock until %s." % meta.get("until", "the lock period ends")
            elif reason == "OPERATION_PENDING":
                hint = " Another change is still being applied; run again in a few minutes."
            module.fail_json(msg="%s: %s.%s" % (what, e, hint), status=e.status, api_code=e.code, reason=reason)
        return out

    def dom(out):
        """The domain from a response (SetDomainPrivacy wraps it)."""
        if isinstance(out, dict) and isinstance(out.get("domain"), dict):
            return out["domain"]
        return out or None

    # Nameservers.
    cur_custom = trim_enum(d.get("nsMode"), "DOMAIN_NS_MODE_") == "custom"
    if p["nameservers"] is not None:
        if not cur_custom or normalize_ns(d.get("nameservers")) != normalize_ns(p["nameservers"]):
            changed = True
            planned.update(ns_mode="custom", nameservers=normalize_ns(p["nameservers"]))
            d = dom(apply("setting nameservers of %s" % name, reg.set_nameservers, name, False, p["nameservers"])) or d
    elif p["use_noderings_dns"] and cur_custom:
        changed = True
        planned.update(ns_mode="noderings")
        d = dom(apply("switching %s to NodeRings DNS" % name, reg.set_nameservers, name, True)) or d

    # Auto-renew.
    if p["auto_renew"] is not None and bool(d.get("autoRenew")) != p["auto_renew"]:
        if p["auto_renew"] and not p["mit_consent"]:
            module.fail_json(msg="Turning auto-renew on lets NodeRings charge your card for renewals. Set mit_consent: true to allow that.")
        changed = True
        planned["auto_renew"] = p["auto_renew"]
        d = dom(apply("setting auto-renew of %s" % name, reg.set_auto_renew, name, p["auto_renew"], p["mit_consent"], p["payment_method_id"])) or d

    # Transfer lock.
    if p["transfer_lock"] is not None and bool(d.get("transferLock")) != p["transfer_lock"]:
        changed = True
        planned["transfer_lock"] = p["transfer_lock"]
        d = dom(apply("setting the transfer lock of %s" % name, reg.set_transfer_lock, name, p["transfer_lock"])) or d

    # WHOIS privacy.
    if p["privacy"] is not None and not privacy_is(d, p["privacy"]):
        if p["privacy"] and d.get("privacyAllowed") is False:
            module.fail_json(msg="WHOIS privacy is not available for .%s domains" % (d.get("tld") or ""))
        changed = True
        planned["whois_privacy"] = p["privacy"]
        if p["privacy"] and not privacy_paid(d):
            if not (p["accept_terms"] or "").strip():
                module.fail_json(msg="WHOIS privacy for %s is a paid add-on. Set accept_terms to the current Domain Registration "
                                     "Terms version to buy it. Nothing was charged." % name)
            if not module.check_mode:
                out = apply("ordering WHOIS privacy for %s" % name, reg.set_privacy, name, True, new_uuid()) or {}
                oid = out.get("orderId") if isinstance(out, dict) else None
                if oid:
                    order = nr.call("reading domain order %s" % oid, reg.get_order, oid)
                    result["order"] = order_view(purchase.pay(order))
                d = nr.call("reading domain %s" % name, reg.get_domain, name) or d
        else:
            d = dom(apply("setting WHOIS privacy of %s" % name, reg.set_privacy, name, p["privacy"])) or d

    # DNSSEC.
    if p["dnssec"] is not None:
        cur = d.get("dnssec") or {}
        cur_mode = trim_enum(cur.get("mode"), "DOMAIN_DNSSEC_MODE_") or "off"
        differs = cur_mode != p["dnssec"]
        if not differs and p["dnssec"] == "custom":
            differs = not same_dnskeys(p["dnssec_keys"], cur.get("dnskeys"))
        if differs:
            if p["dnssec"] != "off" and cur.get("allowed") is False:
                module.fail_json(msg="DNSSEC is not available for .%s domains" % (d.get("tld") or ""))
            changed = True
            planned["dnssec"] = dict(planned.get("dnssec") or {}, mode=p["dnssec"])
            d = dom(apply("setting DNSSEC of %s" % name, reg.set_dnssec, name, p["dnssec"], api_keys(p["dnssec_keys"]))) or d

    after = planned if module.check_mode else domain_view(d)
    finish(changed=changed, domain=after, diff=dict(before=before, after=after), **result)


if __name__ == "__main__":
    main()
