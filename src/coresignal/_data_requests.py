import gzip
import json
import os
import tempfile
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Final, SupportsIndex

from coresignal._core import (
    DownloadFile,
    RequestOptions,
    SendRequest,
    SupportsWriteBytes,
    file_name_segment,
    positive_whole_number,
    request_id_segment,
)
from coresignal._errors import CoresignalError, NotFoundError, no_records
from coresignal._paging import MAPPING_IDS, SINGLE_STRING_IDS
from coresignal._response import ApiResponse
from coresignal.types.data_requests import DataRequestCreated, DataRequestFiles

BASE_PATH: Final = "/cdapi/v2/data_requests"
DEFAULT_POLL_INTERVAL: Final = 10.0
DEFAULT_MAX_WAIT: Final = 1800.0
INVALID_POLL_INTERVAL: Final = "poll_interval must be greater than 0 seconds."
INVALID_MAX_WAIT: Final = "max_wait must be greater than 0 seconds."
FILES_NOT_READY: Final = "The files of data request {request_id} were not ready after {max_wait:g} seconds."
INVALID_DESTINATION: Final = "destination must be a path, or a binary file open for writing."
DESTINATION_IS_FOLDER: Final = "destination is a folder; pass the path of the file to save in it."
INVALID_BULK_ID: Final = "Every ID must be a positive whole number, or a string of its digits; {value!r} is not."
BULK_IDS_PER_REQUEST: Final = 10_000
NO_REQUEST_ID: Final = "The API started the data request without a request_id."
STARTED_REQUEST: Final = (
    "Data request {request_id} was started, so client.data_requests can still wait for it and download its files."
)


@dataclass(frozen=True, slots=True)
class WaitProgress:
    """How a wait for a Bulk Collect request's files is going, passed to ``on_progress`` after each check.

    Attributes:
        request_id: The ``request_id`` of the request being waited for.
        polls: How many times its files have been checked so far, this check included.
        waited: Seconds since the wait for this request began.
    """

    request_id: str
    polls: int
    waited: float


class DataRequests:
    """Bulk Collect requests: check whether their files are ready, wait for them and download them.

    Reach it as ``client.data_requests``. Start a request with ``bulk_collect_ids`` or ``bulk_collect_es_dsl`` on a
    dataset, such as ``client.company_multi_source``, and pass the ``request_id`` it returns to these functions.
    Every function also takes ``timeout`` and ``max_retries`` to override the client's settings for its requests.

    Example:
        >>> started = client.company_multi_source.bulk_collect_ids([12345, 12346])
        >>> request_id = started.data["request_id"]
        >>> for file_name in client.data_requests.wait_for_files(request_id):
        ...     client.data_requests.download(request_id, file_name, file_name.rsplit("/", 1)[-1])
    """

    def __init__(self, send: SendRequest, download: DownloadFile) -> None:
        """Create the endpoint group. The client does this; you do not need to.

        Args:
            send: The client's request method.
            download: The client's method that saves a response body to a file.
        """
        self._send = send
        self._download = download

    def files(
        self,
        request_id: str,
        *,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> ApiResponse[DataRequestFiles]:
        """Check whether a Bulk Collect request's data is ready, and get the names of its files when it is.

        Args:
            request_id: The ``request_id`` a bulk collect function returned.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Returns:
            The names of the files under ``data_request_files``, with status 200, once the data is ready. While the
            data is being prepared, the status is 202 and there is no ``data_request_files``.

        Raises:
            ValueError: When ``request_id`` is not a request ID.
            PaymentRequiredError: When the account does not have enough credits for the request.
            NotFoundError: When the request matched no records, or more than 30 days have passed since the request.
            RequestValidationError: When the request matched more than 10,000 records.
        """
        return self._send(
            "GET",
            f"{BASE_PATH}/{request_id_segment(request_id)}/files",
            options=RequestOptions(timeout=timeout, max_retries=max_retries),
        )

    def wait_for_files(  # noqa: PLR0913  # pylint: disable=too-many-arguments
        self,
        request_id: str,
        *,
        poll_interval: float = DEFAULT_POLL_INTERVAL,
        max_wait: float = DEFAULT_MAX_WAIT,
        on_progress: Callable[[WaitProgress], object] | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> list[str]:
        """Wait until a Bulk Collect request's data is ready, and get the names of its files.

        Calls ``files`` every ``poll_interval`` seconds until the API lists the files. An error from ``files``, such
        as a ``PaymentRequiredError``, is raised at once.

        Args:
            request_id: The ``request_id`` a bulk collect function returned.
            poll_interval: Seconds between two checks. Defaults to 10.
            max_wait: Seconds to wait in total before giving up. Defaults to 1800, half an hour.
            on_progress: Called with a ``WaitProgress`` after each check that finds the files not ready yet, such as
                ``print``. An error it raises ends the wait and is raised. The time it takes counts toward
                ``max_wait``.
            timeout: Seconds to wait at each step of each request, instead of the client's timeout.
            max_retries: Retries for each request, instead of the client's setting.

        Returns:
            The names of the files, to pass to ``download``.

        Raises:
            ValueError: When ``request_id`` is not a request ID, or ``poll_interval`` or ``max_wait`` is not
                greater than 0.
            NotFoundError: When the request matched no records, or more than 30 days have passed since the request.
            TimeoutError: When the files are not ready after ``max_wait`` seconds. The request keeps running, so
                calling ``wait_for_files`` again waits for the same request.
        """
        if poll_interval <= 0:
            raise ValueError(INVALID_POLL_INTERVAL)
        if max_wait <= 0:
            raise ValueError(INVALID_MAX_WAIT)
        started = time.monotonic()
        deadline = started + max_wait
        polls = 0
        while True:
            data = self.files(request_id, timeout=timeout, max_retries=max_retries).data
            names = data.get("data_request_files") if isinstance(data, dict) else None
            if names:
                return list(names)
            polls += 1
            if on_progress is not None:
                on_progress(WaitProgress(request_id=request_id.strip(), polls=polls, waited=time.monotonic() - started))
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(FILES_NOT_READY.format(request_id=request_id, max_wait=max_wait))
            time.sleep(min(poll_interval, remaining))

    def download(
        self,
        request_id: str,
        file_name: str,
        destination: str | os.PathLike[str] | SupportsWriteBytes,
        *,
        timeout: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        """Save one file of a Bulk Collect request, to a path or into an open binary file.

        The file is saved as the API sends it: gzip-compressed JSON. Given a path, the file is written to a
        ``.part`` file of its own next to it first and renamed once all of it has arrived, so a failed download leaves
        no partial file behind, unless the ``.part`` file cannot be removed. A file already at the path is replaced,
        and two downloads to the same path do not mix. Given an open file, such as one from ``open(path, "wb")`` or an
        ``io.BytesIO``, the content is written into it as it arrives and the file stays open; a failed download leaves
        in it what had arrived. Each file can be downloaded as often as needed within 30 days of the request.

        Args:
            request_id: The ``request_id`` a bulk collect function returned.
            file_name: A name from ``data_request_files``, as ``files`` or ``wait_for_files`` returns it.
            destination: A path, whose folder must exist, or a binary file open for writing.
            timeout: Seconds to wait at each step of this request, instead of the client's timeout.
            max_retries: Retries for this request, instead of the client's setting.

        Raises:
            ValueError: When ``request_id`` is not a request ID, ``file_name`` is not a file name, or
                ``destination`` is a folder.
            TypeError: When ``destination`` is neither a path nor an object with a ``write`` method.
            NotFoundError: When the request has no such file, or more than 30 days have passed since the request.
            TransportError: When the connection fails before the whole file has arrived.
        """
        path = f"{BASE_PATH}/{request_id_segment(request_id)}/files/{file_name_segment(file_name)}"
        target: Path | SupportsWriteBytes
        if isinstance(destination, str | os.PathLike):
            target = Path(destination)
            if target.is_dir():
                raise ValueError(DESTINATION_IS_FOLDER)
        elif callable(getattr(destination, "write", None)):
            target = destination
        else:
            raise TypeError(INVALID_DESTINATION)
        self._download(path, target, options=RequestOptions(timeout=timeout, max_retries=max_retries))


def bulk_ids(ids: Iterable[SupportsIndex | str]) -> list[int]:
    if isinstance(ids, str | bytes):
        raise TypeError(SINGLE_STRING_IDS)
    if isinstance(ids, Mapping):
        raise TypeError(MAPPING_IDS)
    numbers: list[int] = []
    for value in ids:
        number = positive_whole_number(value)
        if number is None:
            raise ValueError(INVALID_BULK_ID.format(value=value))
        numbers.append(number)
    return numbers


def bulk_id_batches(ids: Iterable[SupportsIndex | str]) -> list[list[int]]:
    unique = list(dict.fromkeys(bulk_ids(ids)))
    return [unique[start : start + BULK_IDS_PER_REQUEST] for start in range(0, len(unique), BULK_IDS_PER_REQUEST)]


def bulk_records(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals
    data_requests: DataRequests,
    starts: Iterable[Callable[[], ApiResponse[DataRequestCreated]]],
    *,
    poll_interval: float,
    max_wait: float,
    on_progress: Callable[[WaitProgress], object] | None,
    timeout: float | None,
    max_retries: int | None,
) -> Iterator[Any]:
    if poll_interval <= 0:
        raise ValueError(INVALID_POLL_INTERVAL)
    if max_wait <= 0:
        raise ValueError(INVALID_MAX_WAIT)
    failures: list[BaseException] = []
    report = None if on_progress is None else reporting(on_progress, failures)
    nothing_matched: NotFoundError | None = None
    anything_matched = False
    with tempfile.TemporaryFile() as saved:
        for start in starts:
            request_id = started_request_id(start().data)
            try:
                try:
                    file_names = data_requests.wait_for_files(
                        request_id,
                        poll_interval=poll_interval,
                        max_wait=max_wait,
                        on_progress=report,
                        timeout=timeout,
                        max_retries=max_retries,
                    )
                except NotFoundError as error:
                    if error in failures:
                        raise
                    nothing_matched = error
                    continue
                anything_matched = True
                for file_name in file_names:
                    yield from file_records(
                        data_requests, saved, request_id, file_name, timeout=timeout, max_retries=max_retries
                    )
            except (Exception, KeyboardInterrupt) as error:
                error.add_note(STARTED_REQUEST.format(request_id=request_id))
                raise
    if nothing_matched is not None and not anything_matched:
        raise no_records(nothing_matched) from nothing_matched


def reporting(
    on_progress: Callable[[WaitProgress], object], failures: list[BaseException]
) -> Callable[[WaitProgress], None]:
    def report(progress: WaitProgress) -> None:
        try:
            on_progress(progress)
        except BaseException as error:
            failures.append(error)
            raise

    return report


def started_request_id(data: object) -> str:
    request_id = data.get("request_id") if isinstance(data, dict) else None
    if not isinstance(request_id, str):
        raise CoresignalError(NO_REQUEST_ID)
    return request_id


def file_records(  # noqa: PLR0913  # pylint: disable=too-many-arguments
    data_requests: DataRequests,
    saved: IO[bytes],
    request_id: str,
    file_name: str,
    *,
    timeout: float | None,
    max_retries: int | None,
) -> Iterator[Any]:
    saved.seek(0)
    saved.truncate()
    data_requests.download(request_id, file_name, saved, timeout=timeout, max_retries=max_retries)
    saved.seek(0)
    with gzip.open(saved, "rt", encoding="utf-8") as lines:
        for line in lines:
            if line.strip():
                yield json.loads(line)
