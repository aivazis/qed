#!/usr/bin/env python3
# -*- python -*-
# -*- coding: utf-8 -*-
#
# michael a.g. aïvázis <michael.aivazis@para-sim.com>
# (c) 1998-2026 all rights reserved


"""
Check that an S3 archive whose credentials have expired before its first contact renews its
session and mounts its filesystem over the new one
"""

# support
import qed
import sessions

# the first session, whose credentials have expired before the archive is mounted
first = sessions.Session(key="first").expire("list_objects_v2")
# the one with the renewed credentials, which mounts the archive and lists the folder
second = (
    sessions.Session(key="second")
    .list("L0B_L_RRSD", "L1_L_RSLC")
    .list("2025", folder="products/L0B_L_RRSD")
)
# an archive that opens them in turn
archive = sessions.Archive(
    name="tests.archives.s3.renew_mount", uri="s3://qed-tests/products", sessions=[first, second]
)

# list a folder of the archive, which mounts it
entries = archive.contents(uri=qed.primitives.uri.parse("s3://qed-tests/products/L0B_L_RRSD"))
# the listing went through
names = [name for name, _, _ in entries]
# and found what the renewed session saw
assert names == ["2025"], names
# the filesystem was mounted over the renewed session
assert archive.fs.session is second
# and both sessions were asked for everything they were given
assert first.done() and second.done()


# end of file
