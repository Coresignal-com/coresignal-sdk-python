from typing import TypedDict


class DataRequestCreated(TypedDict, total=False):
    """A Bulk Collect request the API has accepted.

    Attributes:
        request_id: The request's ID, to get its files with ``client.data_requests``.
    """

    request_id: str


class DataRequestFiles(TypedDict, total=False):
    """The files of a Bulk Collect request.

    Attributes:
        data_request_files: The names of the files to download. It is missing while the data is being prepared.
    """

    data_request_files: list[str]
