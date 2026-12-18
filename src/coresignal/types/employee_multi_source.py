# Generated from the public Coresignal API specification. Do not edit.
# pylint: disable=line-too-long,too-many-lines

from __future__ import annotations

from typing import Literal, TypeAlias, TypedDict


class AwardsItem(TypedDict, total=False):
    title: str | None
    issuer: str | None
    description: str | None
    date: str | None
    date_year: int | None
    date_month: int | None
    order_in_profile: int | None


class CertificationsItem(TypedDict, total=False):
    title: str | None
    issuer: str | None
    issuer_url: str | None
    credential_id: str | None
    certificate_url: str | None
    certificate_logo_url: str | None
    date_from: str | None
    date_from_year: int | None
    date_from_month: int | None
    date_to: str | None
    date_to_year: int | None
    date_to_month: int | None
    order_in_profile: int | None


class CompaniesEngagedWithItem(TypedDict, total=False):
    id: int | None
    name: str | None
    shorthand_name: str | None
    company_url: str | None
    posts_reacted_count: int | None
    posts_commented_count: int | None
    posts_reposted_count: int | None
    last_signal_date: str | None
    last_engaged_post_url: str | None


class CompaniesMentionedItem(TypedDict, total=False):
    id: int | None
    name: str | None
    shorthand_name: str | None
    company_url: str | None
    mentions_count: int | None


class CompanyStockTickerItem(TypedDict, total=False):
    exchange: str | None
    ticker: str | None


class CoursesItem(TypedDict, total=False):
    organizer: str | None
    title: str | None
    order_in_profile: int | None


class EventsItem(TypedDict, total=False):
    name: str | None
    role: str | None
    date: str | None
    location: str | None


class ExitsItem(TypedDict, total=False):
    company_name: str | None
    company_description: str | None


class ExperienceRecentlyStartedItem(TypedDict, total=False):
    company_id: int | None
    company_name: str | None
    company_url: str | None
    company_shorthand_name: str | None
    date_from: str | None
    date_to: str | None
    title: str | None
    identification_date: str | None


class GitHubReposSummaryItem(TypedDict, total=False):
    name: str | None
    summary: str | None
    stars: int | None
    contributions_count: int | None


class InternalPromotionRate(TypedDict, total=False):
    promotion_count: int | None
    avg_months_per_promotion: float | None
    recently_promoted: bool | None


class LanguageSItem(TypedDict, total=False):
    language: str | None
    proficiency: str | None
    order_in_profile: int | None


LocationCountryIso2Item: TypeAlias = str


ActiveExperienceCompanyIdItem: TypeAlias = int


ExperienceCompanyIdItem: TypeAlias = int


ExcludeLocationCountryIso2Item: TypeAlias = str


ExcludeActiveExperienceCompanyIdItem: TypeAlias = int


class MultiSourceEmployeeFilters(TypedDict, total=False):
    full_name: str | list[str] | None
    """
    Full name.
    """
    headline: str | list[str] | None
    """
    Profile headline.
    """
    summary: str | list[str] | None
    """
    Profile summary.
    """
    keyword: str | list[str] | None
    """
    Searches the summary and the description and position title of every experience; a match in any of them counts.
    """
    inferred_skills: str | list[str] | None
    """
    Skills inferred from the profile. E.g.: 'Python'.
    """
    professional_network_url: str | list[str] | None
    """
    Professional network profile URL or shorthand name.
    """
    is_working: bool | None
    """
    Whether the employee has a current experience.
    """
    is_decision_maker: bool | None
    """
    Whether the employee holds a decision-making position.
    """
    total_experience_duration_months_gte: int | None
    """
    Minimum total work experience in months.
    """
    total_experience_duration_months_lte: int | None
    """
    Maximum total work experience in months.
    """
    projected_total_salary_median_gte: float | None
    """
    Minimum median of the projected total salary, compared in the currency and period stored on the record.
    """
    projected_total_salary_median_lte: float | None
    """
    Maximum median of the projected total salary, compared in the currency and period stored on the record.
    """
    location_full: str | list[str] | None
    """
    Location as a single string. E.g.: 'Berlin, Germany'.
    """
    location_country: str | list[str] | None
    """
    Country name, matched whole and case insensitive. E.g.: 'United States'. A code such as 'US' does not match it; use `location_country_iso2` for codes.
    """
    location_country_iso2: str | list[LocationCountryIso2Item] | None
    """
    Two-letter ISO 3166-1 alpha-2 country code. E.g.: 'US', ['US', 'GB'].
    """
    location_city: str | list[str] | None
    """
    City.
    """
    active_experience_title: str | list[str] | None
    """
    Position title of a current experience.
    """
    active_experience_management_level: str | list[str] | None
    """
    Management level of the current position. E.g.: 'Senior', 'Director'.
    """
    active_experience_department: str | list[str] | None
    """
    Department of the current position. E.g.: 'Engineering and Technical'.
    """
    active_experience_company_id: int | list[ActiveExperienceCompanyIdItem] | None
    """
    Company ID of the current employer.
    """
    active_experience_company_name: str | list[str] | None
    """
    Name of a current employer.
    """
    active_experience_company_industry: str | list[str] | None
    """
    Industry of a current employer.
    """
    active_experience_company_is_saas: bool | None
    """
    Whether a current employer sells software as a service.
    """
    active_experience_company_business_model: str | list[str] | None
    """
    Business model of a current employer.
    """
    active_experience_company_business_areas: str | list[str] | None
    """
    Business areas of a current employer.
    """
    active_experience: bool | None
    """
    true narrows the `experience_` parameters, the null ones included, to a current experience, false to a past one.
    """
    experience_position_title: str | list[str] | None
    """
    Position title of an experience.
    """
    experience_company_name: str | list[str] | None
    """
    Company name of an experience.
    """
    exact_experience_company_name: str | list[str] | None
    """
    Company name of an experience, matched whole and case sensitive.
    """
    experience_company_website: str | list[str] | None
    """
    Company website of an experience, matched on its domain. E.g.: 'coresignal.com'.
    """
    exact_experience_company_website: str | list[str] | None
    """
    Company website of an experience, matched whole.
    """
    experience_company_professional_network_url: str | list[str] | None
    """
    Company professional network URL of an experience. Takes the full URL; a shorthand name does not match.
    """
    experience_company_industry: str | list[str] | None
    """
    Company industry of an experience.
    """
    experience_company_size_range: str | list[str] | None
    """
    Company size range of an experience as stored on the record. E.g.: '1000-5000'.
    """
    experience_company_id: int | list[ExperienceCompanyIdItem] | None
    """
    Company ID of an experience.
    """
    experience_company_employees_count_gte: int | None
    """
    Minimum employee count of the company of an experience.
    """
    experience_company_employees_count_lte: int | None
    """
    Maximum employee count of the company of an experience.
    """
    experience_date_from_gte: str | None
    """
    Earliest start of an experience, as 'YYYY' or 'Month YYYY'. E.g.: '2020', 'January 2020'.
    """
    experience_date_to_lte: str | None
    """
    Latest end of an experience, as 'YYYY' or 'Month YYYY'. A current experience has no end, so it does not match.
    """
    experience_description: str | list[str] | None
    """
    Description of an experience.
    """
    education_institution_name: str | list[str] | None
    """
    Institution name of an education.
    """
    exact_education_institution_name: str | list[str] | None
    """
    Institution name of an education, matched whole and case sensitive.
    """
    education_institution_url: str | list[str] | None
    """
    Institution profile URL of an education.
    """
    education_degree: str | list[str] | None
    """
    Degree of an education. E.g.: 'Bachelor of Science'.
    """
    education_description: str | list[str] | None
    """
    Description of an education.
    """
    education_date_from_year_gte: int | None
    """
    Earliest start year of an education. Four digits.
    """
    education_date_to_year_lte: int | None
    """
    Latest end year of an education. Four digits.
    """
    certifications_title: str | list[str] | None
    """
    Title of a certification.
    """
    created_at_gte: str | None
    """
    Earliest record creation date.
    """
    created_at_lte: str | None
    """
    Latest record creation date.
    """
    updated_at_gte: str | None
    """
    Earliest record update date.
    """
    updated_at_lte: str | None
    """
    Latest record update date.
    """
    is_deleted: int | None
    """
    1 returns only deleted profiles, 0 only profiles that are not deleted. Leave it out to get both.
    """
    exclude_headline: str | list[str] | None
    """
    Profile headline.
    """
    exclude_inferred_skills: str | list[str] | None
    """
    Skills inferred from the profile. E.g.: 'Python'.
    """
    exclude_location_country_iso2: str | list[ExcludeLocationCountryIso2Item] | None
    """
    Two-letter ISO 3166-1 alpha-2 country code. E.g.: 'US', ['US', 'GB'].
    """
    exclude_location_city: str | list[str] | None
    """
    City.
    """
    exclude_active_experience_title: str | list[str] | None
    """
    Position title of a current experience.
    """
    exclude_active_experience_management_level: str | list[str] | None
    """
    Management level of the current position. E.g.: 'Senior', 'Director'.
    """
    exclude_active_experience_department: str | list[str] | None
    """
    Department of the current position. E.g.: 'Engineering and Technical'.
    """
    exclude_active_experience_company_id: int | list[ExcludeActiveExperienceCompanyIdItem] | None
    """
    Company ID of the current employer.
    """
    exclude_active_experience_company_name: str | list[str] | None
    """
    Name of a current employer.
    """
    exclude_active_experience_company_industry: str | list[str] | None
    """
    Industry of a current employer.
    """


MultiSourceEmployeePreview = TypedDict(
    "MultiSourceEmployeePreview",
    {
        "id": int,
        "full_name": str | None,
        "headline": str | None,
        "location_full": str | None,
        "location_country": str | None,
        "connections_count": int | None,
        "followers_count": int | None,
        "company_name": str | None,
        "company_website": str | None,
        "company_industry": str | None,
        "active_experience_title": str | None,
        "active_experience_department": str | None,
        "active_experience_management_level": str | None,
        "company_hq_full_address": str | None,
        "company_hq_country": str | None,
        "_score": float,
    },
    total=False,
)


class OrganizationsItem(TypedDict, total=False):
    organization_name: str | None
    position: str | None
    description: str | None
    date_from: str | None
    date_from_year: int | None
    date_from_month: int | None
    date_to: str | None
    date_to_year: int | None
    date_to_month: int | None
    order_in_profile: int | None


class PartnerInvestmentsItem(TypedDict, total=False):
    announced_date: str | None
    company_name: str | None
    lead_investor: int | None
    funding_round: str | None
    amount_raised: int | None
    investor_name: str | None


class PatentsItem(TypedDict, total=False):
    title: str | None
    status: str | None
    description: str | None
    patent_url: str | None
    date: str | None
    date_year: int | None
    date_month: int | None
    patent_number: str | None
    order_in_profile: int | None


class PeopleEngagedWithItem(TypedDict, total=False):
    id: int | None
    full_name: str | None
    shorthand_name: str | None
    profile_url: str | None
    posts_reacted_count: int | None
    posts_commented_count: int | None
    posts_reposted_count: int | None
    last_signal_date: str | None
    last_engaged_post_url: str | None


class PeopleMentionedItem(TypedDict, total=False):
    id: int | None
    full_name: str | None
    shorthand_name: str | None
    profile_url: str | None
    mentions_count: int | None


class PersonalInvestmentsItem(TypedDict, total=False):
    announced_date: str | None
    company_name: str | None
    lead_investor: int | None
    funding_round: str | None
    amount_raised: int | None


class PostActivityMonthlyInferredItem(TypedDict, total=False):
    month: str | None
    posts_count: int | None
    comments_received_count: int | None
    reactions_received_count: int | None


class PostActivityMonthlyItem(TypedDict, total=False):
    snapshot_date: str | None
    total_posts_count: int | None


class PostHashtagsItem(TypedDict, total=False):
    hashtag: str | None
    posts_count: int | None


class PostReactorsItem(TypedDict, total=False):
    id: int | None
    full_name: str | None
    shorthand_name: str | None
    profile_url: str | None
    posts_reacted_count: int | None
    last_reacted_post_date: str | None
    last_reacted_post_url: str | None


class PostResharersItem(TypedDict, total=False):
    id: int | None
    full_name: str | None
    shorthand_name: str | None
    profile_url: str | None
    posts_reposted_count: int | None
    last_reposted_date: str | None
    last_reposted_post_url: str | None


class PostsCommentedItem(TypedDict, total=False):
    post_url: str | None
    post_date: str | None
    comments_count: int | None


class ProfileCollectionFieldChangesSummaryItem(TypedDict, total=False):
    field_name: str | None
    last_changed_at: str | None


class ProfileRootFieldChangesSummaryItem(TypedDict, total=False):
    field_name: str | None
    change_type: str | None
    last_changed_at: str | None


class ProjectedAdditionalSalaryItem(TypedDict, total=False):
    projected_additional_salary_type: str | None
    projected_additional_salary_p25: float | None
    projected_additional_salary_median: float | None
    projected_additional_salary_p75: float | None


class ProjectsItem(TypedDict, total=False):
    name: str | None
    description: str | None
    project_url: str | None
    date_from: str | None
    date_from_year: int | None
    date_from_month: int | None
    date_to: str | None
    date_to_year: int | None
    date_to_month: int | None
    order_in_profile: int | None


class PublicationSItem(TypedDict, total=False):
    title: str | None
    description: str | None
    publication_url: str | None
    publisher_names: list[str] | None
    date: str | None
    date_year: int | None
    date_month: int | None
    order_in_profile: int | None


class RecommendationsItem(TypedDict, total=False):
    recommendation: str | None
    referee_full_name: str | None
    referee_url: str | None
    order_in_profile: int | None


class TenureStats(TypedDict, total=False):
    avg_tenure_months: float | None
    median_tenure: float | None
    current_tenure: float | None
    longest_tenure: float | None


class TotalExperienceDurationMonthsBreakdownDepartmentItem(TypedDict, total=False):
    department: str | None
    total_experience_duration_months: int | None


class TotalExperienceDurationMonthsBreakdownManagementLevelItem(TypedDict, total=False):
    management_level: str | None
    total_experience_duration_months: int | None


class ActivityItem(TypedDict, total=False):
    activity_url: str | None
    title: str | None
    action: str | None
    created_at: str | None
    updated_at: str | None
    order_in_profile: int | None


class EducationItem(TypedDict, total=False):
    id: str | None
    degree: str | None
    description: str | None
    institution_url: str | None
    institution_website: str | None
    institution_name: str | None
    institution_shorthand_name: str | None
    institution_id: int | None
    institution_full_address: str | None
    institution_country_iso2: str | None
    institution_country_iso3: str | None
    institution_regions: list[str] | None
    institution_city: str | None
    institution_state: str | None
    institution_street: str | None
    institution_zipcode: str | None
    institution_logo_url: str | None
    date_from_year: int | None
    date_to_year: int | None
    activities_and_societies: str | None
    created_at: str | None
    updated_at: str | None
    order_in_profile: int | None


class ExperienceItem(TypedDict, total=False):
    id: str | None
    active_experience: int | None
    position_title: str | None
    department: str | None
    management_level: str | None
    location: str | None
    city: str | None
    state: str | None
    country: str | None
    latitude: float | None
    longitude: float | None
    description: str | None
    date_from: str | None
    date_from_year: int | None
    date_from_month: int | None
    date_to: str | None
    date_to_year: int | None
    date_to_month: int | None
    duration_months: int | None
    company_id: int | None
    company_name: str | None
    company_shorthand_name: str | None
    company_type: str | None
    company_founded_year: int | None
    company_followers_count: int | None
    company_website: str | None
    company_facebook_url: list[str] | None
    company_twitter_url: list[str] | None
    company_logo_url: str | None
    company_size_range: str | None
    company_employees_count: int | None
    company_industry: str | None
    company_categories_and_keywords: list[str] | None
    company_annual_revenue_source_5: int | None
    company_annual_revenue_currency_source_5: str | None
    company_annual_revenue_source_1: float | None
    company_annual_revenue_currency_source_1: str | None
    company_employees_count_change_yearly_percentage: float | None
    company_last_funding_round_date: str | None
    company_last_funding_round_amount_raised: int | None
    company_hq_full_address: str | None
    company_hq_country: str | None
    company_hq_regions: list[str] | None
    company_hq_country_iso2: str | None
    company_hq_country_iso3: str | None
    company_hq_city: str | None
    company_hq_state: str | None
    company_hq_street: str | None
    company_hq_zipcode: str | None
    company_last_updated_at: str | None
    company_stock_ticker: list[CompanyStockTickerItem] | None
    company_is_b2b: int | None
    company_business_areas: list[str] | None
    company_offerings: list[str] | None
    company_is_saas: int | None
    company_business_model: list[str] | None
    created_at: str | None
    updated_at: str | None
    order_in_profile: int | None


MultiSourceEmployeeBundle: TypeAlias = Literal[
    "career_intelligence", "core_employee_data", "employer_information", "social_influence"
]


class PostCommentersItem(TypedDict, total=False):
    id: int | None
    full_name: str | None
    shorthand_name: str | None
    profile_url: str | None
    total_comments_count: int | None
    posts_commented_count: int | None
    last_commented_date: str | None
    posts_commented: list[PostsCommentedItem] | None


class MultiSourceEmployeeResponseModel(TypedDict, total=False):
    id: int | None
    parent_id: int | None
    created_at: str | None
    updated_at: str | None
    checked_at: str | None
    changed_at: str | None
    processed_at: str | None
    experience_change_last_identified_at: str | None
    is_deleted: int | None
    is_parent: int | None
    public_profile_id: int | None
    profile_score: float | None
    facebook_url: str | None
    twitter_url: str | None
    crunchbase_url: str | None
    website: str | None
    historical_ids: list[int] | None
    full_name: str | None
    first_name: str | None
    first_name_initial: str | None
    middle_name: str | None
    middle_name_initial: str | None
    last_name: str | None
    last_name_initial: str | None
    headline: str | None
    summary: str | None
    picture_url: str | None
    location_country: str | None
    location_country_iso2: str | None
    location_country_iso3: str | None
    location_full: str | None
    location_regions: list[str] | None
    location_city: str | None
    location_state: str | None
    location_latitude: float | None
    location_longitude: float | None
    interests: list[str] | None
    inferred_skills: list[str] | None
    historical_skills: list[str] | None
    connections_count: int | None
    followers_count: int | None
    post_frequency_yearly: float | None
    posting_recency: str | None
    engagement_per_post: float | None
    influence_score: float | None
    total_posts_count: int | None
    comments_received_yearly: int | None
    reactions_received_yearly: int | None
    reposts_received_yearly: int | None
    post_frequency_change_percentage: float | None
    engagement_received_change_percentage: float | None
    post_activity_monthly: list[PostActivityMonthlyItem] | None
    post_activity_monthly_inferred: list[PostActivityMonthlyInferredItem] | None
    post_hashtags: list[PostHashtagsItem] | None
    people_mentioned: list[PeopleMentionedItem] | None
    companies_mentioned: list[CompaniesMentionedItem] | None
    people_engaged_with: list[PeopleEngagedWithItem] | None
    companies_engaged_with: list[CompaniesEngagedWithItem] | None
    post_commenters: list[PostCommentersItem] | None
    post_resharers: list[PostResharersItem] | None
    post_reactors: list[PostReactorsItem] | None
    services: str | None
    is_working: int | None
    active_experience_company_id: int | None
    active_experience_company_website: str | None
    active_experience_company_shorthand_name: str | None
    active_experience_company_logo_url: str | None
    active_experience_title: str | None
    active_experience_description: str | None
    active_experience_department: str | None
    active_experience_management_level: str | None
    is_decision_maker: int | None
    total_experience_duration_months: int | None
    total_experience_duration_months_breakdown_department: (
        list[TotalExperienceDurationMonthsBreakdownDepartmentItem] | None
    )
    total_experience_duration_months_breakdown_management_level: (
        list[TotalExperienceDurationMonthsBreakdownManagementLevelItem] | None
    )
    months_in_management: int | None
    tenure_stats: TenureStats | None
    internal_promotion_rate: InternalPromotionRate | None
    experience: list[ExperienceItem] | None
    projected_base_salary_p25: float | None
    projected_base_salary_median: float | None
    projected_base_salary_p75: float | None
    projected_base_salary_period: str | None
    projected_base_salary_currency: str | None
    projected_base_salary_updated_at: str | None
    projected_additional_salary: list[ProjectedAdditionalSalaryItem] | None
    projected_additional_salary_period: str | None
    projected_additional_salary_currency: str | None
    projected_additional_salary_updated_at: str | None
    projected_total_salary_p25: float | None
    projected_total_salary_median: float | None
    projected_total_salary_p75: float | None
    projected_total_salary_period: str | None
    projected_total_salary_currency: str | None
    projected_total_salary_updated_at: str | None
    last_graduation_date: int | None
    institution_ranking_score: float | None
    education_degrees: list[str] | None
    education: list[EducationItem] | None
    recommendations_count: int | None
    recommendations: list[RecommendationsItem] | None
    activity: list[ActivityItem] | None
    awards_count: int | None
    awards: list[AwardsItem] | None
    courses: list[CoursesItem] | None
    certifications_count: int | None
    certifications: list[CertificationsItem] | None
    languages: list[LanguageSItem] | None
    patents_count: int | None
    patents_topics: list[str] | None
    patents: list[PatentsItem] | None
    publications_count: int | None
    publications_topics: list[str] | None
    publications: list[PublicationSItem] | None
    projects_count: int | None
    projects_topics: list[str] | None
    projects: list[ProjectsItem] | None
    organizations: list[OrganizationsItem] | None
    personal_investments: list[PersonalInvestmentsItem] | None
    partner_investments: list[PartnerInvestmentsItem] | None
    exits: list[ExitsItem] | None
    events: list[EventsItem] | None
    github_url: str | None
    github_username: str | None
    github_mapping_confidence: int | None
    github_contributions_count: int | None
    github_repos_summary: list[GitHubReposSummaryItem] | None
    profile_root_field_changes_summary: list[ProfileRootFieldChangesSummaryItem] | None
    profile_collection_field_changes_summary: list[ProfileCollectionFieldChangesSummaryItem] | None
    experience_recently_started: list[ExperienceRecentlyStartedItem] | None
    experience_recently_closed: list[ExperienceRecentlyStartedItem] | None
