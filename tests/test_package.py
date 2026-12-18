import dataclasses
import inspect
from importlib.metadata import metadata
from importlib.resources import files

import coresignal

DOCUMENTED_SPECIAL_METHODS = frozenset({"__init__", "__iter__", "__enter__", "__exit__", "__str__", "__reduce__"})


def _own_docstring(public: object) -> str | None:
    if not inspect.isclass(public):
        return inspect.getdoc(public)
    docstring: str | None = vars(public).get("__doc__")
    if docstring and dataclasses.is_dataclass(public) and docstring.startswith(f"{public.__name__}("):
        return None
    return docstring


class TestPackage:
    def test_package_exports_the_public_api(self) -> None:
        assert set(coresignal.__all__) == {
            "APIStatusError",
            "AgenticSearch",
            "ApiResponse",
            "AuthenticationError",
            "CollectManyResult",
            "CompanyMultiSource",
            "CompanyPost",
            "Coresignal",
            "CoresignalError",
            "CreditLimitError",
            "DataRequests",
            "EmployeeMultiSource",
            "EmployeePost",
            "JobMultiSource",
            "NlQueryResult",
            "NoRecordsError",
            "NotFoundError",
            "Paginator",
            "PaymentRequiredError",
            "PostSearchAndCollectResult",
            "PostSearchAndCollectResume",
            "RateLimitError",
            "WaitProgress",
            "RequestValidationError",
            "SearchAndCollectResult",
            "SearchAndCollectResume",
            "ServerError",
            "TransportError",
            "__version__",
        }
        assert all(hasattr(coresignal, name) for name in coresignal.__all__)

    def test_every_public_name_and_method_has_a_docstring(self) -> None:
        missing = []
        for name in coresignal.__all__:
            public = getattr(coresignal, name)
            if isinstance(public, str):
                continue
            if not _own_docstring(public):
                missing.append(name)
            if not inspect.isclass(public):
                continue
            for attribute, member in vars(public).items():
                generated = attribute == "__init__" and dataclasses.is_dataclass(public)
                documented_name = not attribute.startswith("_") or attribute in DOCUMENTED_SPECIAL_METHODS
                if documented_name and callable(member) and not generated and not member.__doc__:
                    missing.append(f"{name}.{attribute}")

        assert not missing

    def test_every_error_is_a_coresignal_error(self) -> None:
        errors = [getattr(coresignal, name) for name in coresignal.__all__ if name.endswith("Error")]

        assert errors
        assert all(issubclass(error, coresignal.CoresignalError) for error in errors)

    def test_package_ships_py_typed_marker(self) -> None:
        assert files("coresignal").joinpath("py.typed").is_file()

    def test_package_declares_the_mit_licence(self) -> None:
        package = metadata("coresignal")

        assert package["License-Expression"] == "MIT"
        assert package["License-File"] == "LICENSE"
