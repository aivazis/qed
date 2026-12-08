#!/usr/bin/env python3
# -*- python -*-
# -*- coding: utf-8 -*-
#
# michael a.g. aïvázis <michael.aivazis@para-sim.com>
# (c) 1998-2026 all rights reserved


"""
Check that the credentials a mounted S3 archive hands to a reader are good when it hands them
out: the archive checks them first, and renews its session when they have expired
"""

# support
import sessions

# the first session, which mounts the archive and then expires
first = sessions.Session(key="first").list("L0B_L_RRSD").expire("get_object")
# and the one with the renewed credentials, which the archive hands out without asking S3
second = sessions.Session(key="second")
# an archive that opens them in turn
archive = sessions.Archive(
    name="tests.archives.s3.renew_credentials",
    uri="s3://qed-tests/products",
    sessions=[first, second],
)

# mount the archive, while its first credentials are still good
archive.mount()
# ask for its credentials, once they have expired
credentials = archive.credentials()
# they are the renewed ones
assert credentials["access_key"] == "second", credentials["access_key"]
# in the region of the archive
assert credentials["region"] == "us-west-2", credentials["region"]
# the filesystem lists through the renewed session too
assert archive.fs.session is second
# and both sessions were asked for everything they were given
assert first.done() and second.done()


# end of file
