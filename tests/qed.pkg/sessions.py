# -*- python -*-
# -*- coding: utf-8 -*-
#
# michael a.g. aïvázis <michael.aivazis@para-sim.com>
# (c) 1998-2026 all rights reserved


"""
Stand-ins for the AWS sessions of an S3 archive, whose S3 clients give answers set in advance, so
the drivers can expire and renew credentials without reaching AWS
"""

# externals
import boto3
import botocore.stub

# support
import qed


class Session:
    """
    A session with credentials of its own, whose S3 client gives the answers it is told to give
    """

    # interface
    @property
    def region_name(self) -> str | None:
        """
        The region of my credentials
        """
        # the real session knows
        return self.session.region_name

    def get_credentials(self):
        """
        Hand off my credentials
        """
        # the real session holds them
        return self.session.get_credentials()

    def client(self, service: str, **kwds):
        """
        Hand off my S3 client, the only one i make
        """
        # whatever the caller asked for
        return self.s3

    def expire(self, operation: str):
        """
        Refuse the next {operation} because my credentials have expired
        """
        # the way S3 says so
        self.stubber.add_client_error(
            operation,
            service_error_code="ExpiredToken",
            service_message="The provided token has expired.",
            http_status_code=400,
        )
        # all done
        return self

    def list(self, *names: str, folder: str = "products"):
        """
        Answer the next listing of the archive with the folders in {names}, which live in
        {folder}, the root of the archive unless told otherwise
        """
        # the folders right under {folder}
        prefixes = [{"Prefix": f"{folder}/{name}/"} for name in names]
        # in a single page
        self.stubber.add_response(
            "list_objects_v2",
            {"CommonPrefixes": prefixes, "IsTruncated": False, "KeyCount": len(names)},
        )
        # all done
        return self

    def done(self) -> bool:
        """
        Check whether every answer i was given has been asked for
        """
        # attempt to
        try:
            # ask the stubber
            self.stubber.assert_no_pending_responses()
        # if some are left
        except AssertionError:
            # i am not done
            return False
        # otherwise, i am
        return True

    # metamethods
    def __init__(self, key: str, **kwds):
        # chain up
        super().__init__(**kwds)
        # a real session with made-up credentials, which answers for its keys and its region
        self.session = boto3.Session(
            aws_access_key_id=key,
            aws_secret_access_key=f"{key}-secret",
            aws_session_token=f"{key}-token",
            region_name="us-west-2",
        )
        # its S3 client
        self.s3 = self.session.client("s3")
        # whose answers are set in advance
        self.stubber = botocore.stub.Stubber(self.s3)
        # from now on
        self.stubber.activate()
        # all done
        return


class Archive(qed.archives.s3, family="tests.archives.s3.sessions"):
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


# end of file
