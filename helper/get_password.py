#!/usr/bin/env python3
# -*- encoding: utf-8; py-indent-offset: 4 -*-

#
# (C) 2026 Heinlein Consulting GmbH
# Robert Sander <r.sander@heinlein-support.de>
#

from cmk.utils import password_store
from sys import argv

pw = password_store.lookup(
    pw_id=argv[1],
    pw_file=password_store.password_store_path()
)

print(pw)
