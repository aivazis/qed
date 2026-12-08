#!/usr/bin/env python3
# -*- python -*-
# -*- coding: utf-8 -*-
#
# michael a.g. aïvázis <michael.aivazis@para-sim.com>
# (c) 1998-2026 all rights reserved


"""
Check that an S3 archive that was never mounted, such as one restored with the readers of a
saved session, checks its credentials before handing them to a reader, renews its session when
they have expired, and still mounts nothing
"""

# support
import qed
import sessions


class Archive(qed.archives.s3, family="tests.archives.s3.archive_s3_renew_unmounted"):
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


# the first session, whose credentials expire before they are handed out
first = sessions.Session(key="first").expire("get_object")
# and the one with the renewed credentials, which the archive hands out without asking S3
second = sessions.Session(key="second")
# an archive that opens them in turn
archive = Archive(
    name="tests.archives.s3.renew_unmounted",
    uri="s3://qed-tests/products",
    sessions=[first, second],
)

# ask for its credentials
credentials = archive.credentials()
# they are the renewed ones
assert credentials["access_key"] == "second", credentials["access_key"]
# the archive is still not mounted
assert archive.fs is None
# and both sessions were asked for everything they were given
assert first.done() and second.done()


# end of file
