# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from ansible_collections.noderings.cloud.plugins.modules import domain_contact
from ansible_collections.noderings.cloud.tests.unit.plugins.modules.registrar_fakeapi import CONTACT_ID, registrar_api

CONTACT = dict(label="Main contact", kind="organization", first_name="Ada", last_name="Lovelace", organization="Example B.V.",
               email="Hostmaster@example.com", phone="+31201234567", street="Keizersgracht 1", city="Amsterdam",
               postal_code="1015 AA", country="nl", is_default=True)


def test_create_update_delete(api, run):
    state = registrar_api(api)
    r = run(domain_contact, CONTACT, check_mode=True)
    assert r["changed"] and api.writes() == []
    r = run(domain_contact, CONTACT)
    assert r["changed"] and r["contact"]["id"] == CONTACT_ID and r["contact"]["kind"] == "organization"
    body = state["contacts"][CONTACT_ID]
    assert body["country"] == "NL" and body["email"] == "hostmaster@example.com" and body["kind"] == "DOMAIN_CONTACT_KIND_ORGANIZATION"
    assert not run(domain_contact, CONTACT)["changed"]
    r = run(domain_contact, dict(label="Main contact", city="Rotterdam"))
    assert r["changed"] and state["contacts"][CONTACT_ID]["city"] == "Rotterdam"
    assert state["contacts"][CONTACT_ID]["firstName"] == "Ada"
    r = run(domain_contact, dict(label="Main contact", state="absent"))
    assert r["changed"] and state["contacts"] == {}


def test_create_needs_the_required_fields(api, run):
    registrar_api(api)
    r = run(domain_contact, dict(label="x", email="a@example.com"))
    assert r["failed"] and "first_name" in r["msg"]


def test_registrant_change_is_reported(api, run):
    state = registrar_api(api)
    run(domain_contact, CONTACT)
    state["contacts"][CONTACT_ID]["domainCount"] = 1
    r = run(domain_contact, dict(label="Main contact", email="new@example.com"))
    assert r["changed"] and r["registrant_change_required"] and r["affected_domains"] == ["example.com"]
    r = run(domain_contact, dict(label="Main contact", state="absent"))
    assert r["failed"] and "live domain" in r["msg"]
