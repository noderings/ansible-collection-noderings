#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: domain_contact
short_description: Manage NodeRings domain contacts
version_added: 0.3.0
description:
  - Creates, updates and deletes the contacts (registrant, admin, tech) used to register domains.
  - Contacts are matched by O(label), or by O(id) when given, so keep labels unique.
  - ICANN requires accurate contact data. The registrant email is verified after a registration; a domain whose
    registrant does not confirm within 14 days is suspended until they do.
  - Changing the name, organization or email of a contact that is the registrant of live domains starts a
    change-of-registrant confirmation (emailed to the registrant) and can lock those domains against transfers for 60 days.
    The module then returns RV(registrant_change_required=true) with the affected domains.
author:
  - Shaygun (@shaygun)
extends_documentation_fragment:
  - noderings.cloud.noderings
  - noderings.cloud.attributes
attributes:
  check_mode:
    support: full
  diff_mode:
    support: full
options:
  label:
    description:
      - Your name for the contact, for example C(Main contact). Required to create a contact.
    type: str
  id:
    description:
      - ID of an existing contact.
    type: str
  state:
    description:
      - V(absent) deletes the contact. A contact still used by live domains cannot be deleted; replace it on those domains first.
    type: str
    choices: [present, absent]
    default: present
  kind:
    description:
      - Whether the registrant is a person or an organization.
    type: str
    choices: [individual, organization]
  first_name:
    description: First name. Required to create a contact.
    type: str
  last_name:
    description: Last name. Required to create a contact.
    type: str
  organization:
    description: Organization name. Required when O(kind=organization).
    type: str
  email:
    description: Email address. Required to create a contact.
    type: str
  phone:
    description: Phone number in E.164 format, for example C(+31201234567). Required to create a contact.
    type: str
  phone_ext:
    description: Phone extension.
    type: str
  fax:
    description: Fax number.
    type: str
  street:
    description: Street and number. Required to create a contact.
    type: str
  street2:
    description: Second address line.
    type: str
  city:
    description: City. Required to create a contact.
    type: str
  region:
    description: State, province or region.
    type: str
  postal_code:
    description: Postal code.
    type: str
  country:
    description: Country as an ISO 3166-1 alpha-2 code, for example C(NL). Required to create a contact.
    type: str
  vat_id:
    description: VAT ID of an organization.
    type: str
  extension_data:
    description:
      - Extra fields some TLDs need, keyed by TLD (see the TLD requirements in the portal or API).
    type: dict
  is_default:
    description: Use this contact for new registrations by default.
    type: bool
  consent_publish:
    description: Allow publishing the contact data in WHOIS/RDAP where the registry would otherwise redact it.
    type: bool
  tlds:
    description:
      - Also validate the contact against the rules of these TLDs, for example C([de, eu]).
    type: list
    elements: str
seealso:
  - module: noderings.cloud.domain
"""

EXAMPLES = r"""
- name: The contact used for new domains
  noderings.cloud.domain_contact:
    label: Main contact
    kind: organization
    first_name: Ada
    last_name: Lovelace
    organization: Example B.V.
    email: hostmaster@example.com
    phone: "+31201234567"
    street: Keizersgracht 1
    city: Amsterdam
    postal_code: 1015 AA
    country: NL
    is_default: true
    tlds: [nl, eu]

- name: Delete a contact no domain uses any more
  noderings.cloud.domain_contact:
    label: Old contact
    state: absent
"""

RETURN = r"""
contact:
  description: The contact. Empty after O(state=absent).
  returned: always
  type: dict
  sample:
    id: 6a1f0c3e-2222-4c4c-8a8a-123456789abc
    label: Main contact
    kind: organization
    email: hostmaster@example.com
    email_verified: true
    country: NL
    domain_count: 2
registrant_change_required:
  description: The change started a change-of-registrant confirmation for live domains.
  returned: when the contact was updated
  type: bool
affected_domains:
  description: Domains waiting for the change-of-registrant confirmation.
  returned: when RV(registrant_change_required=true)
  type: list
  elements: str
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.noderings.cloud.plugins.module_utils.noderings import (
    NodeRingsModule,
    noderings_argument_spec,
)
from ansible_collections.noderings.cloud.plugins.module_utils.registrar import (
    CONTACT_KINDS,
    RegistrarClient,
    contact_view,
)

# Module option -> API field.
FIELDS = [
    ("label", "label"), ("first_name", "firstName"), ("last_name", "lastName"), ("organization", "organization"),
    ("email", "email"), ("phone", "phone"), ("phone_ext", "phoneExt"), ("fax", "fax"), ("street", "street"),
    ("street2", "street2"), ("city", "city"), ("region", "state"), ("postal_code", "postalCode"), ("country", "country"),
    ("vat_id", "vatId"), ("extension_data", "extensionData"), ("is_default", "isDefault"), ("consent_publish", "consentPublish"),
]
REQUIRED_ON_CREATE = ["label", "first_name", "last_name", "email", "phone", "street", "city", "country"]


def norm(api_key, value):
    if value is None:
        return None
    if api_key == "country":
        return value.strip().upper()
    if api_key == "email":
        return value.strip().lower()
    if isinstance(value, str):
        return value.strip()
    return value


def wanted_input(params, current=None):
    """The full DomainContactInput: current values overlaid with the options that are set."""
    cur = current or {}
    out = {"kind": cur.get("kind") or "DOMAIN_CONTACT_KIND_INDIVIDUAL"}
    for _opt, api in FIELDS:
        if api in cur:
            out[api] = cur[api]
    if params.get("kind"):
        out["kind"] = CONTACT_KINDS[params["kind"]]
    for opt, api in FIELDS:
        if params.get(opt) is not None:
            out[api] = norm(api, params[opt])
    return out


def differs(current, wanted):
    for k, v in wanted.items():
        c = current.get(k)
        if k == "email" and c:
            c = c.lower()
        if k == "extensionData":
            if (c or {}) != (v or {}):
                return True
            continue
        if isinstance(v, bool):
            if bool(c) != v:
                return True
            continue
        if (c or "") != (v or ""):
            return True
    return False


def main():
    argument_spec = noderings_argument_spec()
    argument_spec.update(
        label=dict(type="str"),
        id=dict(type="str"),
        state=dict(type="str", default="present", choices=["present", "absent"]),
        kind=dict(type="str", choices=["individual", "organization"]),
        first_name=dict(type="str"),
        last_name=dict(type="str"),
        organization=dict(type="str"),
        email=dict(type="str"),
        phone=dict(type="str"),
        phone_ext=dict(type="str"),
        fax=dict(type="str"),
        street=dict(type="str"),
        street2=dict(type="str"),
        city=dict(type="str"),
        region=dict(type="str"),
        postal_code=dict(type="str"),
        country=dict(type="str"),
        vat_id=dict(type="str"),
        extension_data=dict(type="dict"),
        is_default=dict(type="bool"),
        consent_publish=dict(type="bool"),
        tlds=dict(type="list", elements="str"),
    )
    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True, required_one_of=[("label", "id")])
    p = module.params
    nr = NodeRingsModule(module)
    reg = RegistrarClient(nr.client)

    contacts = nr.call("listing domain contacts", reg.list_contacts) or []
    if p["id"]:
        contact = next((c for c in contacts if c.get("id") == p["id"]), None)
        if not contact and p["state"] == "present":
            module.fail_json(msg="domain contact %s does not exist" % p["id"])
    else:
        matches = [c for c in contacts if (c.get("label") or "") == p["label"]]
        if len(matches) > 1:
            module.fail_json(msg="%d domain contacts are labelled %s; pass the ID of the one you mean" % (len(matches), p["label"]),
                             ids=[c.get("id") for c in matches])
        contact = matches[0] if matches else None
    before = contact_view(contact)
    tlds = [t.strip().lower().lstrip(".") for t in p["tlds"] or []]

    if p["state"] == "absent":
        if not contact:
            module.exit_json(changed=False, contact={})
        if int(contact.get("domainCount") or 0) > 0:
            module.fail_json(msg="domain contact %s is used by %s live domain(s). Replace it on those domains first."
                             % (contact.get("label") or contact.get("id"), contact.get("domainCount")))
        if not module.check_mode:
            nr.call("deleting domain contact %s" % contact.get("id"), reg.delete_contact, contact["id"])
        module.exit_json(changed=True, contact={}, diff=dict(before=before, after={}))

    if not contact:
        missing = [o for o in REQUIRED_ON_CREATE if not p.get(o)]
        if p["kind"] == "organization" and not p["organization"]:
            missing.append("organization")
        if missing:
            module.fail_json(msg="creating a domain contact needs: %s" % ", ".join(missing))
        body = wanted_input(p)
        after = contact_view(body)
        if module.check_mode:
            module.exit_json(changed=True, contact=after, diff=dict(before={}, after=after))
        created = nr.call("creating domain contact %s" % p["label"], reg.create_contact, body, tlds)
        after = contact_view(created)
        module.exit_json(changed=True, contact=after, diff=dict(before={}, after=after))

    body = wanted_input(p, contact)
    if not differs(contact, body):
        module.exit_json(changed=False, contact=before)
    if module.check_mode:
        after = contact_view(dict(contact, **body))
        module.exit_json(changed=True, contact=after, diff=dict(before=before, after=after))
    out = nr.call("updating domain contact %s" % contact["id"], reg.update_contact, contact["id"], body, tlds) or {}
    after = contact_view(out.get("contact") or contact)
    result = dict(registrant_change_required=bool(out.get("registrantChangeRequired")))
    if result["registrant_change_required"]:
        result["affected_domains"] = out.get("affectedDomains") or []
        module.warn("The registrant of %s must confirm this change by email; until then the old data stays at the registry."
                    % ", ".join(result["affected_domains"]))
    module.exit_json(changed=True, contact=after, diff=dict(before=before, after=after), **result)


if __name__ == "__main__":
    main()
