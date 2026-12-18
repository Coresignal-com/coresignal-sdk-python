import inspect
from types import ModuleType
from typing import Any, get_args, is_typeddict

import pytest

import coresignal.types
from coresignal.types import company_multi_source, employee_multi_source, job_multi_source

GENERATED = [company_multi_source, employee_multi_source, job_multi_source]


def typed_dicts(module: ModuleType) -> list[Any]:
    return [value for _, value in inspect.getmembers(module) if is_typeddict(value)]


def optional_keys(typed_dict: type) -> set[str]:
    keys: frozenset[str] = vars(typed_dict)["__optional_keys__"]
    return set(keys)


class TestGeneratedTypes:
    @pytest.mark.parametrize(
        ("module", "expected"),
        [
            (
                company_multi_source,
                {"MultiSourceCompanyResponseModel", "MultiSourceCompanyPreview", "MultiSourceCompanyFilters"},
            ),
            (
                employee_multi_source,
                {"MultiSourceEmployeeResponseModel", "MultiSourceEmployeePreview"},
            ),
            (
                job_multi_source,
                {"MultiSourceJobResponseModel", "MultiSourceJobPreview"},
            ),
        ],
    )
    def test_generated_types_exist(self, module: ModuleType, expected: set[str]) -> None:
        names = {typed_dict.__name__ for typed_dict in typed_dicts(module)}

        assert expected <= names

    @pytest.mark.parametrize("module", GENERATED)
    def test_error_and_es_dsl_body_types_are_left_out(self, module: ModuleType) -> None:
        assert not [name for name in dir(module) if name.endswith(("EsQuery", "ValidationError"))]

    @pytest.mark.parametrize("module", GENERATED)
    def test_every_generated_field_is_optional(self, module: ModuleType) -> None:
        assert all(not typed_dict.__required_keys__ for typed_dict in typed_dicts(module))

    @pytest.mark.parametrize(
        "preview",
        [
            company_multi_source.MultiSourceCompanyPreview,
            employee_multi_source.MultiSourceEmployeePreview,
            job_multi_source.MultiSourceJobPreview,
        ],
    )
    def test_generated_keys_are_the_json_keys(self, preview: type) -> None:
        assert "_score" in optional_keys(preview)

    @pytest.mark.parametrize("module", GENERATED)
    def test_no_generated_name_carries_an_internal_module_prefix(self, module: ModuleType) -> None:
        assert not [name for name in dir(module) if "__" in name.strip("_")]

    def test_company_filters_take_the_public_professional_network_name(self) -> None:
        keys = optional_keys(company_multi_source.MultiSourceCompanyFilters)

        assert sorted(key for key in keys if key.endswith("_url")) == ["professional_network_url"]

    def test_employee_filters_take_the_public_professional_network_names(self) -> None:
        keys = optional_keys(employee_multi_source.MultiSourceEmployeeFilters)

        assert {"professional_network_url", "experience_company_professional_network_url"} <= keys

    @pytest.mark.parametrize(
        "filters",
        [company_multi_source.MultiSourceCompanyFilters, employee_multi_source.MultiSourceEmployeeFilters],
    )
    def test_multi_source_filters_take_is_deleted(self, filters: type) -> None:
        assert "is_deleted" in optional_keys(filters)

    def test_company_records_carry_processed_at(self) -> None:
        assert "processed_at" in optional_keys(company_multi_source.MultiSourceCompanyResponseModel)

    def test_employee_experience_carries_location_shorthand_name_and_timestamps(self) -> None:
        assert {
            "city",
            "state",
            "country",
            "latitude",
            "longitude",
            "company_shorthand_name",
            "created_at",
            "updated_at",
        } <= optional_keys(employee_multi_source.ExperienceItem)

    def test_employee_education_carries_shorthand_name_and_timestamps(self) -> None:
        assert {"institution_shorthand_name", "created_at", "updated_at"} <= optional_keys(
            employee_multi_source.EducationItem
        )

    def test_job_company_ids_keep_every_source_id(self) -> None:
        assert {"li_company_id", "gd_company_id", "ind_company_id"} <= optional_keys(job_multi_source.CompanyIdsItem)


class TestBundles:
    def test_company_bundles_come_from_the_spec(self) -> None:
        assert set(get_args(company_multi_source.MultiSourceCompanyBundle)) == {
            "company_intelligence",
            "core_company_data",
            "financial_information",
            "growth_signals",
            "workforce_intelligence",
        }

    def test_employee_bundles_come_from_the_spec(self) -> None:
        assert set(get_args(employee_multi_source.MultiSourceEmployeeBundle)) == {
            "career_intelligence",
            "core_employee_data",
            "employer_information",
            "social_influence",
        }

    def test_jobs_have_no_bundles(self) -> None:
        assert not [name for name in dir(job_multi_source) if name.endswith("Bundle")]


class TestHandWrittenTypes:
    def test_hand_written_types_are_exported(self) -> None:
        assert set(coresignal.types.__all__) == {
            "AgenticSearchEntity",
            "AgenticSearchMode",
            "DataRequestCreated",
            "DataRequestFiles",
            "InjectedSynonym",
            "SemanticSearchMetadata",
            "SemanticSearchResult",
        }

    def test_agentic_search_modes_and_entities_match_the_api(self) -> None:
        assert get_args(coresignal.types.AgenticSearchMode) == ("fast", "advanced")
        assert get_args(coresignal.types.AgenticSearchEntity) == ("employee", "company", "job")
