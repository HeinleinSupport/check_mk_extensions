#!/usr/bin/env python3
# -*- encoding: utf-8; py-indent-offset: 4 -*-

# (c) 2021 Heinlein Support GmbH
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


class MsexchDatabaseSizeConfig(BaseModel):
    deploy: str


def get_msexch_database_size_files(confm: MsexchDatabaseSizeConfig) -> Iterable[Plugin | PluginConfig]:

    if confm.deploy != "deploy":
        return

    yield Plugin(
        base_os=OS.WINDOWS,
        source=Path("msexch_database_size.ps1"),
    )


bakery_plugin_msexch_database_size = BakeryPlugin(
    name="msexch_database_size",
    parameter_parser=MsexchDatabaseSizeConfig.model_validate,
    default_parameters=None,
    files_function=get_msexch_database_size_files,
)
