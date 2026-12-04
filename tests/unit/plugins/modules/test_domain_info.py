# -*- coding: utf-8 -*-
# Copyright (c) NodeRings contributors
# GNU General Public License v3.0+ (see LICENSES/GPL-3.0-or-later.txt or https://www.gnu.org/licenses/gpl-3.0.txt)
# SPDX-License-Identifier: GPL-3.0-or-later

from __future__ import absolute_import, division, print_function

__metaclass__ = type

from ansible_collections.noderings.cloud.plugins.modules import domain_info
from ansible_collections.noderings.cloud.tests.unit.plugins.modules.registrar_fakeapi import domain, registrar_api


def test_lists_checks_and_prices(api, run):
    state = registrar_api(api)
    state["domains"]["example.com"] = domain("example.com")
    r = run(domain_info, dict(check=["Example.dev."], tld_prices=True))
    assert [d["name"] for d in r["domains"]] == ["example.com"]
    assert r["availability"][0]["name"] == "example.dev" and r["availability"][0]["availability"] == "available"
    assert r["tld_prices"][0]["register_price"] == "12.10"
    assert api.writes() == [("POST", "/v1/registrar/check")]


def test_one_domain_with_events(api, run):
    state = registrar_api(api)
    state["domains"]["example.com"] = domain("example.com")
    r = run(domain_info, dict(name="example.com", include_events=True))
    assert r["domains"][0]["events"][0]["kind"] == "registered"
    assert run(domain_info, dict(name="missing.com"))["domains"] == []
