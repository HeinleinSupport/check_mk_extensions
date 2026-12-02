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

from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel

from cmk.bakery.v2_unstable import BakeryPlugin, OS, Plugin, PluginConfig


class SambaSyncreplConfig(BaseModel):
    deploy: bool


def get_samba_syncrepl_files(confm: SambaSyncreplConfig) -> Iterable[Plugin | PluginConfig]:
    if not confm.deploy:
        return

    yield Plugin(
        base_os=OS.LINUX,
        source=Path("samba_syncrepl"),
    )


bakery_plugin_samba_syncrepl = BakeryPlugin(
    name="samba_syncrepl",
    parameter_parser=SambaSyncreplConfig.model_validate,
    default_parameters=None,
    files_function=get_samba_syncrepl_files,
)
