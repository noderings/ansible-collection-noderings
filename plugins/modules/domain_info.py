#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r"""
module: domain_info
short_description: List NodeRings domains, check availability and TLD prices
version_added: 0.3.0
description:
  - Lists the domains the organization holds, or one by name, optionally with its activity log.
  - Checks whether names can be registered and what they cost, and lists TLD prices
    (registration, renewal, transfer, restore and the WHOIS privacy add-on, in USD).
author:
  - Shaygun (@shaygun)
extends_documentation_fragment:
  - noderings.cloud.noderings
  - noderings.cloud.attributes
attributes:
  check_mode:
    support: full
  diff_mode:
    support: none
options:
  name:
    description:
      - Only return this domain.
    type: str
  include_events:
    description:
      - Also return the latest activity of each returned domain (one extra request per domain).
    type: bool
    default: false
  check:
    description:
      - Check availability and prices of these names (at most 25), for example C(example.com).
    type: list
    elements: str
  tld_prices:
    description:
      - Also return the price list of every TLD NodeRings sells.
    type: bool
    default: false
  featured_only:
    description:
      - With O(tld_prices=true), only return the featured TLDs.
    type: bool
    default: false
seealso:
  - module: noderings.cloud.domain
"""

EXAMPLES = r"""
- name: Is the name free, and what does it cost?
  noderings.cloud.domain_info:
    check: [example.com, example.dev]
  register: found

- name: All domains, then the ones that will not renew
  noderings.cloud.domain_info:
  register: all_domains

- ansible.builtin.debug:
    msg: "{{ all_domains.domains | selectattr('auto_renew', 'false') | map(attribute='name') | list }}"

- name: One domain with its activity log
  noderings.cloud.domain_info:
    name: example.com
    include_events: true
"""

RETURN = r"""
domains:
  description: Domains held by the organization (only O(name) when set). With O(include_events=true) each has C(events).
  returned: always
  type: list
  elements: dict
availability:
  description: One result per name in O(check).
  returned: when O(check) is set
  type: list
  elements: dict
  sample:
    - name: example.com
      availability: available
      currency: USD
      first_year_price: "12.10"
      renewal_price: "12.10"
      privacy_price: "2.99"
      privacy_allowed: true
      dnssec_allowed: true
tld_prices:
  description: Price list per TLD.
  returned: when O(tld_prices=true)
  type: list
  elements: dict
"""

from ansible.module_utils.basic import AnsibleModule
from ansible_collections.noderings.cloud.plugins.module_utils.noderings import (
    NodeRingsModule,
    noderings_argument_spec,
    snake,
    trim_enum,
)
from ansible_collections.noderings.cloud.plugins.module_utils.registrar import (
    RegistrarClient,
    availability_view,
    domain_view,
    normalize_domain,
)


def main():
    argument_spec = noderings_argument_spec()
    argument_spec.update(
        name=dict(type="str"),
        include_events=dict(type="bool", default=False),
        check=dict(type="list", elements="str"),
        tld_prices=dict(type="bool", default=False),
        featured_only=dict(type="bool", default=False),
    )
    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    p = module.params
    nr = NodeRingsModule(module)
    reg = RegistrarClient(nr.client)
    result = {}

    if p["name"]:
        name = normalize_domain(p["name"])
        d = nr.call("reading domain %s" % name, reg.get_domain, name)
        domains = [d] if d else []
    else:
        domains = nr.call("listing domains", reg.list_domains) or []
    views = []
    for d in domains:
        v = domain_view(d)
        if p["include_events"]:
            events = nr.call("reading activity of %s" % d.get("name"), reg.list_domain_events, d.get("name"))
            v["events"] = [dict(snake(e), kind=trim_enum(e.get("kind"), "DOMAIN_EVENT_KIND_")) for e in events or []]
        views.append(v)
    result["domains"] = views

    if p["check"]:
        names = [normalize_domain(n) for n in p["check"] if normalize_domain(n)]
        if len(names) > 25:
            module.fail_json(msg="check takes at most 25 names")
        if names:
            res = nr.call("checking availability", reg.check_domains, names)
            result["availability"] = [availability_view(r) for r in res or []]
        else:
            result["availability"] = []

    if p["tld_prices"]:
        tlds = nr.call("listing TLD prices", reg.list_tld_prices, p["featured_only"]) or []
        result["tld_prices"] = [snake(t) for t in tlds]

    module.exit_json(changed=False, **result)


if __name__ == "__main__":
    main()
