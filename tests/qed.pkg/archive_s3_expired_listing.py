#!/usr/bin/env python3
# -*- python -*-
# -*- coding: utf-8 -*-
#
# michael a.g. aïvázis <michael.aivazis@para-sim.com>
# (c) 1998-2026 all rights reserved


"""
Check that a listing of a mounted S3 archive whose credentials have expired fails, without trying
again, and that the archive lets go of its session; the next listing opens one with whatever
credentials there are by then, and the filesystem lists through it and keeps what it listed before
"""

# support
import qed
import sessions


class Archive(qed.archives.s3, family="tests.archives.s3.archive_s3_expired_listing"):
    """
    An S3 archive that opens the sessions it is given, in order, and none once they run out
    """

    # interface
    def session(self):
        """
        Open my next session, unless i have one already
        """
        # if i have none
        if self._session is None:
            # take the next one, or none when they have run out
            self._session = self.sessions.pop(0) if self.sessions else None
        # hand it off
        return self._session

    # metamethods
    def __init__(self, sessions: list, **kwds):
        # chain up
        super().__init__(**kwds)
        # the sessions to open, in order
        self.sessions = list(sessions)
        # all done
        return


# the first session, which mounts the archive and then expires
first = sessions.Session(key="first").list("L0B_L_RRSD", "L1_L_RSLC").expire("list_objects_v2")
# the one with the refreshed credentials, which lists the folder
second = sessions.Session(key="second").list("2025", folder="products/L0B_L_RRSD")
# an archive that opens them in turn
archive = Archive(
    name="tests.archives.s3.expired_listing",
    uri="s3://qed-tests/products",
    sessions=[first, second],
)

# attempt to
try:
    # list a folder, after the credentials of the first session have expired
    archive.contents(uri=qed.primitives.uri.parse("s3://qed-tests/products/L0B_L_RRSD"))
    # which must fail
    assert False, "the listing with expired credentials succeeded"
# because the credentials have expired
except qed.filesystem.exceptions.ExpiredCredentialsError:
    # as expected
    pass
# the archive let go of its session
assert archive._session is None
# and did not open another to try again
assert archive.sessions == [second], archive.sessions

# list the folder again
entries = archive.contents(uri=qed.primitives.uri.parse("s3://qed-tests/products/L0B_L_RRSD"))
# the listing went through
names = [name for name, _, _ in entries]
# and found what the new session saw
assert names == ["2025"], names
# the filesystem lists through the new session
assert archive.fs.session is second
# and still knows the folders it listed over the first one
assert set(archive.fs.contents) == {"L0B_L_RRSD", "L1_L_RSLC"}, set(archive.fs.contents)
# and both sessions were asked for everything they were given
assert first.done() and second.done()


# end of file
