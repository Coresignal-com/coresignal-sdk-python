# Generated from the public Coresignal API specification. Do not edit.
# pylint: disable=line-too-long,too-many-lines

from __future__ import annotations

from typing import TypedDict


class CompanyIdsItem(TypedDict, total=False):
    li_company_id: str | int | None
    gd_company_id: str | int | None
    ind_company_id: str | int | None


class CompanyLocationItem(TypedDict, total=False):
    location_address: str | None
    is_primary: int | None


class CompanyTechnologyItem(TypedDict, total=False):
    technology: str | None
    first_verified_at: str | None
    last_verified_at: str | None


class JobSourceItem(TypedDict, total=False):
    source_id: str | int | None
    source: str | None
    updated_at: str | None
    url: str | None
    status: str | None


MultiSourceJobPreview = TypedDict(
    "MultiSourceJobPreview",
    {
        "id": int,
        "created_at": str | None,
        "title": str | None,
        "location": str | None,
        "company_name": str | None,
        "_score": float,
    },
    total=False,
)


class RecruiterItem(TypedDict, total=False):
    profile_url: str | None
    full_name: str | None
    first_name: str | None
    middle_name: str | None
    last_name: str | None


class SalaryItem(TypedDict, total=False):
    min_value: float | None
    max_value: float | None
    currency: str | None
    type: str | None
    text: str | None
    source: str | None


class MultiSourceJobResponseModel(TypedDict, total=False):
    id: int | None
    job_id_expired: int | None
    created_at: str | None
    updated_at: str | None
    date_posted: str | None
    valid_through: str | None
    status: int | None
    location: str | None
    country: str | None
    city: str | None
    state: str | None
    latitude: float | None
    longitude: float | None
    title: str | None
    description: str | None
    department: str | None
    management_level: str | None
    is_decision_maker: bool | None
    seniority: str | None
    functions: list[str] | None
    external_url: str | None
    recruiter: RecruiterItem | None
    applicants_count: str | None
    employment_type: list[str] | None
    job_sources: list[JobSourceItem] | None
    company_ids: CompanyIdsItem | None
    company_name: str | None
    company_url: str | None
    company_domain: str | None
    company_logo_url: str | None
    company_description: str | None
    company_size_range: str | None
    company_employees_count: int | None
    company_followers: int | None
    company_industry: str | None
    company_enriched_keywords: list[str] | None
    company_hq_region: list[str] | None
    company_hq_country: str | None
    company_hq_country_iso2: str | None
    company_hq_country_iso3: str | None
    company_hq_location: str | None
    company_hq_full_address: str | None
    company_hq_city: str | None
    company_hq_state: str | None
    company_hq_street: str | None
    company_hq_zipcode: str | None
    company_locations_full: list[CompanyLocationItem] | None
    company_last_funding_round_type: str | None
    company_last_funding_round_announced_date: str | None
    company_last_funding_round_lead_investors: list[str] | None
    company_last_funding_round_amount_raised: int | None
    company_last_funding_round_amount_raised_currency: str | None
    company_last_funding_round_num_investors: int | None
    company_technologies: list[CompanyTechnologyItem] | None
    company_type: str | None
    salary: list[SalaryItem] | None
    benefits: list[str] | None
    is_urgently_hiring: bool | None
    is_easy_apply: bool | None
    is_responsive_employer: bool | None
    shift_schedule: list[str] | None
    accepts_remote: bool | None
