#!/usr/bin/env python3
# -*- encoding: utf-8; py-indent-offset: 4 -*-

# (c) 2016 Heinlein Consulting GmbH
#          Robert Sander <r.sander@heinlein-support.de>

# This is free software;  you can redistribute it and/or modify it
# under the  terms of the  GNU General Public License  as published by
# the Free Software Foundation in version 2.  This file is distributed
# in the hope that it will be useful, but WITHOUT ANY WARRANTY;  with-
# out even the implied warranty of  MERCHANTABILITY  or  FITNESS FOR A
# PARTICULAR PURPOSE. See the  GNU General Public License for more de-
# ails.  You should have  received  a copy of the  GNU  General Public
# License along with GNU Make; see the file  COPYING.  If  not,  write
# to the Free Software Foundation, Inc., 51 Franklin St,  Fifth Floor,
# Boston, MA 02110-1301 USA.

import time
import json
from collections.abc import Mapping # type: ignore
from typing import Any # type: ignore

from cmk.agent_based.v2 import (
    AgentSection,
    check_levels,
    CheckPlugin,
    CheckResult,
    DiscoveryResult,
    Metric,
    render,
    Result,
    RuleSetType,
    Service,
    ServiceLabel,
    State,
    StringTable,
)

from cmk.ccc import debug
from pprint import pprint

SambaSyncreplSection = Mapping[str, Any]

def parse_samba_syncrepl(string_table: StringTable) -> SambaSyncreplSection:
    section = {}

    flatten = [ x for x in string_table if not isinstance(x, list) ] + [ e for each in string_table for e in each if isinstance(each, list) ]
    json_string = " ".join(flatten)

    if debug.enabled():
        print("json_string: ")
        print(json_string)

    json_data = json.loads(json_string)

    if debug.enabled():
        print("json_data: ")
        pprint(json_data)

    for direction in ["repsFrom", "repsTo"]:
        for data in json_data.get(direction, []):
            section.setdefault(data["DSA"], {})
            section[data["DSA"]].setdefault(data["NC dn"], {})
            section[data["DSA"]][data["NC dn"]][direction] = {}
            for attr in ["consecutive failures", "is deleted", "last attempt message", "last attempt time"]:
                section[data["DSA"]][data["NC dn"]][direction][attr] = data[attr]

    if debug.enabled():
        print("section: ")
        pprint(section)
    return section

agent_section_samba_syncrepl = AgentSection(
    name="samba_syncrepl",
    parse_function=parse_samba_syncrepl,
)

def discover_samba_syncrepl(section: SambaSyncreplSection) -> DiscoveryResult:
    for dsa in section:
        yield Service(item=dsa, parameters={"naming contexts": list(section[dsa].keys())})

def check_samba_syncrepl(item: str, params, section: SambaSyncreplSection) -> CheckResult:
    if debug.enabled():
        print("item: ")
        pprint(item)
        pprint(params)
        pprint(section)
    if item in section:
        for nc in params.get("naming contexts", []):
            if nc not in section[item]:
                yield Result(state=State.UNKNOWN, summary=f"NC {nc} not found")
        for nc, dirdata in section[item].items():
            if nc not in params.get("naming contexts", []):
                yield Result(state=State.WARN, summary=f"NC {nc} is new")
            for direction, data in dirdata.items():
                state = State.OK
                if data["consecutive failures"] > 0:
                    state = State.WARN
                if data["last attempt message"] != "was successful":
                    state = State.CRIT
                yield Result(state=state, notice=f"{nc} {direction} {data['last attempt message']}")

check_plugin_samba_syncrepl = CheckPlugin(
    name="samba_syncrepl",
    service_name="Samba Syncrepl %s",
    sections=["samba_syncrepl"],
    discovery_function=discover_samba_syncrepl,
    check_function=check_samba_syncrepl,
    check_default_parameters={},
    check_ruleset_name="samba_syncrepl",
)
