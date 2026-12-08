#!/usr/bin/env python3
# -*- python -*-
# -*- coding: utf-8 -*-
#
# michael a.g. aïvázis <michael.aivazis@para-sim.com>
# (c) 1998-2026 all rights reserved


"""
Check that an S3 archive renews its session once per request: when the renewed credentials have
expired too, the refusal stands, and no third session is opened
"""

# support
import qed
import sessions

# the first session, which mounts the archive and then expires
first = sessions.Session(key="first").list("L0B_L_RRSD").expire("list_objects_v2")
# the renewed one, whose credentials have expired too
second = sessions.Session(key="second").expire("list_objects_v2")
# and one more, which the request must not reach
third = sessions.Session(key="third").list("2025", folder="products/L0B_L_RRSD")
# an archive that opens them in turn
archive = sessions.Archive(
    name="tests.archives.s3.renew_expired",
    uri="s3://qed-tests/products",
    sessions=[first, second, third],
)

# attempt to
try:
    # list a folder of the archive
    archive.contents(uri=qed.primitives.uri.parse("s3://qed-tests/products/L0B_L_RRSD"))
    # which must fail
    assert False, "the listing with expired credentials succeeded"
# because the credentials have expired
except qed.filesystem.exceptions.ExpiredCredentialsError:
    # as expected
    pass
# the archive renewed its session once
assert archive.session() is second
# and left the third one alone
assert archive.sessions == [third], archive.sessions


# end of file
