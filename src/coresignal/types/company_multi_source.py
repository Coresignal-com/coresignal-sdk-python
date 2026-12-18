# Generated from the public Coresignal API specification. Do not edit.
# pylint: disable=line-too-long,too-many-lines

from __future__ import annotations

from typing import Literal, TypeAlias, TypedDict


class AcquiredBySummary(TypedDict, total=False):
    acquirer_name: str | None
    announced_date: str | None
    price: int | None
    currency: str | None


class AcquisitionListSource1Item(TypedDict, total=False):
    acquiree_name: str | None
    announced_date: str | None
    price: str | None
    currency: str | None


class AcquisitionListSource2Item(TypedDict, total=False):
    acquiree_name: str | None
    announced_date: str | None
    price: int | None
    currency: str | None


class AcquisitionListSource5Item(TypedDict, total=False):
    acquiree_name: str | None
    announced_date: str | None
    price: str | None
    currency: str | None


class ActiveJobPostingsCountByMonthItem(TypedDict, total=False):
    active_job_postings_count: int | None
    date: str | None


class ActiveJobPostingsCountChange(TypedDict, total=False):
    current: int | None
    change_monthly: int | None
    change_monthly_percentage: float | None
    change_quarterly: int | None
    change_quarterly_percentage: float | None
    change_yearly: int | None
    change_yearly_percentage: float | None


class ActiveJobPostingsItem(TypedDict, total=False):
    job_posting_id: int | None
    job_posting_title: str | None


class AdditionalPayValuesItem(TypedDict, total=False):
    additional_pay_p25: float | None
    additional_pay_median: float | None
    additional_pay_p75: float | None
    additional_pay_type: str | None


class AffiliatedPagesItem(TypedDict, total=False):
    id: str | None
    affiliated_company_id: int | None
    url: str | None
    name: str | None
    location: str | None
    industry: str | None


class AvgTenureByDepartmentMonths(TypedDict, total=False):
    medical: float | None
    sales: float | None
    hr: float | None
    legal: float | None
    marketing: float | None
    finance: float | None
    technical: float | None
    consulting: float | None
    operations: float | None
    product: float | None
    general_management: float | None
    administrative: float | None
    customer_service: float | None
    project_management: float | None
    design: float | None
    research: float | None
    trades: float | None
    real_estate: float | None
    education: float | None
    other_department: float | None


class AvgTenureBySeniorityMonths(TypedDict, total=False):
    owner: float | None
    founder: float | None
    clevel: float | None
    partner: float | None
    vp: float | None
    head: float | None
    director: float | None
    manager: float | None
    senior: float | None
    intern: float | None
    specialist: float | None
    other_management: float | None


class BaseSalaryItem(TypedDict, total=False):
    title: str | None
    salary_p25: float | None
    salary_median: float | None
    salary_p75: float | None
    currency: str | None
    pay_period: str | None
    salary_updated_at: str | None


class CompanyLocationsFullRegionsItem(TypedDict, total=False):
    region: str | None


class CompanyUpdatesItem(TypedDict, total=False):
    followers: int | None
    date: str | None
    description: str | None
    reactions_count: int | None
    comments_count: int | None
    reshared_post_author: str | None
    reshared_post_author_url: str | None
    reshared_post_author_headline: str | None
    reshared_post_description: str | None
    reshared_post_followers: int | None
    reshared_post_date: str | None


class CompetitorsItem(TypedDict, total=False):
    company_name: str | None
    similarity_score: int | None


class CompetitorsWebsitesItem(TypedDict, total=False):
    website: str | None
    similarity_score: int | None
    total_website_visits_monthly: int | None
    category: str | None
    rank_category: int | None


class DeparturesCountByMonthItem(TypedDict, total=False):
    departures_count: int | None
    date: str | None


class EmployeeAttritionRateByMonthItem(TypedDict, total=False):
    employee_attrition_rate: float | None
    date: str | None


class EmployeeReviewsScoreAggregatedByMonthItem(TypedDict, total=False):
    aggregated_score: float | None
    date: str | None


class EmployeeReviewsScoreAggregatedChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreBreakdown(TypedDict, total=False):
    business_outlook: float | None
    career_opportunities: float | None
    ceo_approval: float | None
    compensation_benefits: float | None
    culture_values: float | None
    diversity_inclusion: float | None
    recommend: float | None
    senior_management: float | None
    work_life_balance: float | None


class EmployeeReviewsScoreBusinessOutlookByMonthItem(TypedDict, total=False):
    business_outlook_score: float | None
    date: str | None


class EmployeeReviewsScoreBusinessOutlookChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreCareerOpportunitiesByMonthItem(TypedDict, total=False):
    career_opportunities_score: float | None
    date: str | None


class EmployeeReviewsScoreCareerOpportunitiesChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreCeoApprovalByMonthItem(TypedDict, total=False):
    ceo_approval_score: float | None
    date: str | None


class EmployeeReviewsScoreCeoApprovalChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreCompensationBenefitsByMonthItem(TypedDict, total=False):
    compensation_benefits_score: float | None
    date: str | None


class EmployeeReviewsScoreCompensationBenefitsChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreCultureValuesByMonthItem(TypedDict, total=False):
    culture_values_score: float | None
    date: str | None


class EmployeeReviewsScoreCultureValuesChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreDistribution(TypedDict, total=False):
    score_1: float | None
    score_2: float | None
    score_3: float | None
    score_4: float | None
    score_5: float | None


class EmployeeReviewsScoreDiversityInclusionByMonthItem(TypedDict, total=False):
    diversity_inclusion_score: float | None
    date: str | None


class EmployeeReviewsScoreDiversityInclusionChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreRecommendByMonthItem(TypedDict, total=False):
    recommend_score: float | None
    date: str | None


class EmployeeReviewsScoreRecommendChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreSeniorManagementByMonthItem(TypedDict, total=False):
    senior_management_score: float | None
    date: str | None


class EmployeeReviewsScoreSeniorManagementChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeeReviewsScoreWorkLifeBalanceByMonthItem(TypedDict, total=False):
    work_life_balance_score: float | None
    date: str | None


class EmployeeReviewsScoreWorkLifeBalanceChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class EmployeesCountBreakdownByDepartment(TypedDict, total=False):
    employees_count_medical: int | None
    employees_count_sales: int | None
    employees_count_hr: int | None
    employees_count_legal: int | None
    employees_count_marketing: int | None
    employees_count_finance: int | None
    employees_count_technical: int | None
    employees_count_consulting: int | None
    employees_count_operations: int | None
    employees_count_product: int | None
    employees_count_general_management: int | None
    employees_count_administrative: int | None
    employees_count_customer_service: int | None
    employees_count_project_management: int | None
    employees_count_design: int | None
    employees_count_research: int | None
    employees_count_trades: int | None
    employees_count_real_estate: int | None
    employees_count_education: int | None
    employees_count_other_department: int | None


class EmployeesCountBreakdownByDepartmentByMonthItem(TypedDict, total=False):
    employees_count_breakdown_by_department: EmployeesCountBreakdownByDepartment | None
    date: str | None


class EmployeesCountBreakdownByRegion(TypedDict, total=False):
    employees_count_eastern_europe: int | None
    employees_count_latin_america: int | None
    employees_count_southern_europe: int | None
    employees_count_sub_saharan_africa: int | None
    employees_count_central_asia: int | None
    employees_count_northern_america: int | None
    employees_count_australia_new_zealand: int | None
    employees_count_northern_europe: int | None
    employees_count_south_eastern_asia: int | None
    employees_count_polynesia: int | None
    employees_count_southern_asia: int | None
    employees_count_northern_africa: int | None
    employees_count_melanesia: int | None
    employees_count_western_europe: int | None
    employees_count_western_asia: int | None
    employees_count_eastern_asia: int | None
    employees_count_micronesia: int | None
    employees_count_unknown: int | None


class EmployeesCountBreakdownByRegionByMonthItem(TypedDict, total=False):
    employees_count_breakdown_by_region: EmployeesCountBreakdownByRegion | None
    date: str | None


class EmployeesCountBreakdownBySeniority(TypedDict, total=False):
    employees_count_owner: int | None
    employees_count_founder: int | None
    employees_count_clevel: int | None
    employees_count_partner: int | None
    employees_count_vp: int | None
    employees_count_head: int | None
    employees_count_director: int | None
    employees_count_manager: int | None
    employees_count_senior: int | None
    employees_count_intern: int | None
    employees_count_specialist: int | None
    employees_count_other_management: int | None


class EmployeesCountBreakdownBySeniorityByMonthItem(TypedDict, total=False):
    employees_count_breakdown_by_seniority: EmployeesCountBreakdownBySeniority | None
    date: str | None


class EmployeesCountByCountry(TypedDict, total=False):
    country: str | None
    employee_count: int | None


class EmployeesCountByCountryByMonthItem(TypedDict, total=False):
    employees_count_by_country: list[EmployeesCountByCountry] | None
    date: str | None


class EmployeesCountByMonthItem(TypedDict, total=False):
    employees_count: int | None
    date: str | None


class EmployeesCountChange(TypedDict, total=False):
    current: int | None
    change_monthly: int | None
    change_monthly_percentage: float | None
    change_quarterly: int | None
    change_quarterly_percentage: float | None
    change_yearly: int | None
    change_yearly_percentage: float | None


class EmployeesCountInferredByMonthItem(TypedDict, total=False):
    employees_count_inferred: int | None
    date: str | None


class FeaturedEmployeesItem(TypedDict, total=False):
    id: str | None
    full_name: str | None
    headline: str | None
    profile_url: str | None


class IncomeStatementsItem(TypedDict, total=False):
    cost_of_goods_sold: float | None
    cost_of_goods_sold_currency: str | None
    ebit: float | None
    ebitda: float | None
    ebitda_margin: float | None
    ebit_margin: float | None
    earnings_per_share: float | None
    gross_profit: float | None
    gross_profit_margin: float | None
    income_tax_expense: float | None
    interest_expense: float | None
    interest_income: float | None
    net_income: float | None
    period_display_end_date: str | None
    period_end_date: str | None
    period_type: str | None
    pre_tax_profit: float | None
    revenue: float | None
    total_operating_expense: float | None


class KeyEmployeeChangeEventsItem(TypedDict, total=False):
    employee_change_event_name: str | None
    employee_change_event_date: str | None
    employee_change_event_url: str | None


class KeyExecutiveArrivalsItem(TypedDict, total=False):
    parent_id: int | None
    member_full_name: str | None
    member_position_title: str | None
    arrival_date: str | None


class KeyExecutiveDeparturesItem(TypedDict, total=False):
    parent_id: int | None
    member_full_name: str | None
    member_position_title: str | None
    departure_date: str | None


class KeyExecutivesItem(TypedDict, total=False):
    parent_id: int | None
    member_full_name: str | None
    member_position_title: str | None


HqCountryIso2Item: TypeAlias = str


ExcludeHqCountryIso2Item: TypeAlias = str


class MultiSourceCompanyFilters(TypedDict, total=False):
    name: str | list[str] | None
    """
    Company name. Searches the name, its aliases and the legal name.
    """
    exact_name: str | list[str] | None
    """
    Company name, matched whole and case sensitive.
    """
    website: str | list[str] | None
    """
    Company website. Searches the URL, its domain and known aliases.
    """
    exact_website: str | list[str] | None
    """
    Company website, matched whole.
    """
    professional_network_url: str | list[str] | None
    """
    Professional network URL or shorthand name.
    """
    hq_country: str | list[str] | None
    """
    Headquarters country name. E.g.: 'United States'. Matches words within the name, so 'States' also matches United States; the `exact_` variant matches the whole name.
    """
    exact_hq_country: str | list[str] | None
    """
    Headquarters country name, matched whole and case insensitive. E.g.: 'United States'.
    """
    hq_country_iso2: str | list[HqCountryIso2Item] | None
    """
    Two-letter ISO 3166-1 alpha-2 country code of the headquarters. E.g.: 'US', ['US', 'GB'].
    """
    hq_city: str | list[str] | None
    """
    Headquarters city.
    """
    hq_state: str | list[str] | None
    """
    Headquarters state or region.
    """
    hq_location: str | list[str] | None
    """
    Headquarters location as a single string.
    """
    industry: str | list[str] | None
    """
    Industry. E.g.: 'Software', 'Software | Internet'.
    """
    exact_industry: str | list[str] | None
    """
    Industry, matched whole and case sensitive.
    """
    size_range: str | list[str] | None
    """
    Employee size range as stored on the record. E.g.: '51-200'.
    """
    employees_count_gte: int | None
    """
    Minimum employee count.
    """
    employees_count_lte: int | None
    """
    Maximum employee count.
    """
    founded_year_gte: int | None
    """
    Earliest founding year. Four digits.
    """
    founded_year_lte: int | None
    """
    Latest founding year. Four digits.
    """
    type: str | list[str] | None
    """
    Company type. E.g.: 'Privately Held'.
    """
    is_b2b: bool | None
    """
    Whether the company sells to businesses.
    """
    is_public: bool | None
    """
    Whether the company is publicly traded.
    """
    is_saas: bool | None
    """
    Whether the company sells software as a service.
    """
    business_model: str | list[str] | None
    """
    Business model.
    """
    description: str | list[str] | None
    """
    Company description. Searches the description and its enriched variant.
    """
    categories_and_keywords: str | list[str] | None
    """
    Categories and keywords.
    """
    business_areas: str | list[str] | None
    """
    Business areas.
    """
    offerings: str | list[str] | None
    """
    Offerings.
    """
    technologies_used: str | list[str] | None
    """
    Technology used by the company. E.g.: 'Salesforce'. Matched as text, so a value contained in a longer technology name also matches.
    """
    active_job_postings_count_gte: int | None
    """
    Minimum number of active job postings.
    """
    active_job_postings_count_lte: int | None
    """
    Maximum number of active job postings.
    """
    active_job_postings_title: str | list[str] | None
    """
    Title of an active job posting.
    """
    revenue_gte: float | None
    """
    Minimum annual revenue. Matches if either revenue source is in range.
    """
    revenue_lte: float | None
    """
    Maximum annual revenue. Matches if either revenue source is in range.
    """
    last_funding_round_type: str | list[str] | None
    """
    Type of the last funding round. E.g.: 'Series A'. Matched as text, so a value contained in a longer type also matches: 'Seed' returns Pre-Seed rounds too.
    """
    last_funding_round_date_gte: str | None
    """
    Earliest announcement date of the last funding round.
    """
    last_funding_round_date_lte: str | None
    """
    Latest announcement date of the last funding round.
    """
    created_at_gte: str | None
    """
    Earliest record creation date.
    """
    created_at_lte: str | None
    """
    Latest record creation date.
    """
    last_updated_at_gte: str | None
    """
    Earliest record update date.
    """
    last_updated_at_lte: str | None
    """
    Latest record update date.
    """
    source_id: str | list[str] | None
    """
    External source identifier. Matched as text, so a value contained in a longer id also matches.
    """
    is_deleted: int | None
    """
    1 returns only deleted companies, 0 only companies that are not deleted. Leave it out to get both.
    """
    exclude_name: str | list[str] | None
    """
    Company name. Searches the name, its aliases and the legal name.
    """
    exclude_exact_name: str | list[str] | None
    """
    Company name, matched whole and case sensitive.
    """
    exclude_website: str | list[str] | None
    """
    Company website. Searches the URL, its domain and known aliases.
    """
    exclude_hq_country: str | list[str] | None
    """
    Headquarters country name. E.g.: 'United States'. Matches words within the name, so 'States' also matches United States; the `exact_` variant matches the whole name.
    """
    exclude_exact_hq_country: str | list[str] | None
    """
    Headquarters country name, matched whole and case insensitive. E.g.: 'United States'.
    """
    exclude_hq_country_iso2: str | list[ExcludeHqCountryIso2Item] | None
    """
    Two-letter ISO 3166-1 alpha-2 country code of the headquarters. E.g.: 'US', ['US', 'GB'].
    """
    exclude_industry: str | list[str] | None
    """
    Industry. E.g.: 'Software', 'Software | Internet'.
    """
    exclude_exact_industry: str | list[str] | None
    """
    Industry, matched whole and case sensitive.
    """
    exclude_type: str | list[str] | None
    """
    Company type. E.g.: 'Privately Held'.
    """
    exclude_description: str | list[str] | None
    """
    Company description. Searches the description and its enriched variant.
    """
    exclude_categories_and_keywords: str | list[str] | None
    """
    Categories and keywords.
    """
    exclude_business_areas: str | list[str] | None
    """
    Business areas.
    """
    exclude_offerings: str | list[str] | None
    """
    Offerings.
    """
    exclude_technologies_used: str | list[str] | None
    """
    Technology used by the company. E.g.: 'Salesforce'. Matched as text, so a value contained in a longer technology name also matches.
    """


MultiSourceCompanyPreview = TypedDict(
    "MultiSourceCompanyPreview",
    {
        "id": int,
        "company_name": str | None,
        "website": str | None,
        "unique_domain": bool | None,
        "size_range": str | None,
        "employees_count": int | None,
        "industry": str | None,
        "hq_country": str | None,
        "company_logo": str | None,
        "_score": float,
    },
    total=False,
)


class NewsArticlesItem(TypedDict, total=False):
    headline: str | None
    published_date: str | None
    summary: str | None
    article_url: str | None
    source: str | None


class ParentCompanyInformation(TypedDict, total=False):
    parent_company_id: int | None
    parent_company_name: str | None
    parent_company_website: str | None
    date: str | None


class PartnerIdentifiersItem(TypedDict, total=False):
    name: str | None
    entity_id: int | None
    entity: str | None


class ProductPricingSummaryItem(TypedDict, total=False):
    details: str | None
    price: str | None
    type: str | None


class ProductReviewsScoreByMonthItem(TypedDict, total=False):
    product_reviews_score: float | None
    date: str | None


class ProductReviewsScoreChange(TypedDict, total=False):
    current: float | None
    change_monthly: float | None
    change_quarterly: float | None
    change_yearly: float | None


class ProductReviewsScoreDistribution(TypedDict, total=False):
    score_1: int | None
    score_2: int | None
    score_3: int | None
    score_4: int | None
    score_5: int | None


class RevenueQuarterly(TypedDict, total=False):
    value: float | None
    currency: str | None


class SimilarPagesItem(TypedDict, total=False):
    id: str | None
    name: str | None
    industry: str | None
    url: str | None
    location: str | None


class Source1AnnualRevenue(TypedDict, total=False):
    annual_revenue: float | None
    annual_revenue_currency: str | None


class Source4AnnualRevenueRange(TypedDict, total=False):
    annual_revenue_range_from: float | None
    annual_revenue_range_to: float | None
    annual_revenue_range_currency: str | None


class Source5AnnualRevenue(TypedDict, total=False):
    annual_revenue: int | None
    annual_revenue_currency: str | None


class Source6AnnualRevenueRange(TypedDict, total=False):
    annual_revenue_range_from: float | None
    annual_revenue_range_to: float | None
    annual_revenue_range_currency: str | None


class Status(TypedDict, total=False):
    value: str | None
    comment: str | None


class StockInformationItem(TypedDict, total=False):
    closing_price: float | None
    currency: str | None
    date: str | None
    marketcap: float | None


class StockTickerItem(TypedDict, total=False):
    exchange: str | None
    ticker: str | None


class TechnologyItem(TypedDict, total=False):
    technology: str | None
    first_verified_at: str | None
    last_verified_at: str | None


class TopNextCompaniesItem(TypedDict, total=False):
    company_id: int | None
    company_name: str | None
    count: int | None


class TopPreviousCompaniesItem(TypedDict, total=False):
    company_id: int | None
    company_name: str | None
    count: int | None


class TotalSalaryItem(TypedDict, total=False):
    title: str | None
    salary_p25: float | None
    salary_median: float | None
    salary_p75: float | None
    currency: str | None
    pay_period: str | None
    salary_updated_at: str | None


class TotalWebsiteVisitsByMonthItem(TypedDict, total=False):
    total_website_visits: int | None
    date: str | None


class TotalWebsiteVisitsChange(TypedDict, total=False):
    current: int | None
    change_monthly: int | None
    change_monthly_percentage: float | None
    change_quarterly: int | None
    change_quarterly_percentage: float | None
    change_yearly: int | None
    change_yearly_percentage: float | None


class VisitsBreakdownByAge(TypedDict, total=False):
    age_18_24_percentage: float | None
    age_25_34_percentage: float | None
    age_35_44_percentage: float | None
    age_45_54_percentage: float | None
    age_55_64_percentage: float | None
    age_65_plus_percentage: float | None


class VisitsBreakdownByCountryItem(TypedDict, total=False):
    country: str | None
    percentage: float | None
    percentage_monthly_change: float | None


class VisitsBreakdownByGender(TypedDict, total=False):
    male_percentage: float | None
    female_percentage: float | None


MultiSourceCompanyBundle: TypeAlias = Literal[
    "company_intelligence", "core_company_data", "financial_information", "growth_signals", "workforce_intelligence"
]


class AdditionalPayItem(TypedDict, total=False):
    title: str | None
    additional_pay_values: list[AdditionalPayValuesItem] | None
    currency: str | None
    pay_period: str | None
    salary_updated_at: str | None


class CompanyLocationsFullItem(TypedDict, total=False):
    location_address: str | None
    is_primary: int | None
    city: str | None
    state: str | None
    street: str | None
    zip_code: str | None
    latitude: float | None
    longitude: float | None
    country: str | None
    country_iso_2: str | None
    country_iso_3: str | None
    regions: list[CompanyLocationsFullRegionsItem] | None


class InvestorsItem(TypedDict, total=False):
    name: str | None
    entity_id: int | None
    entity: str | None
    is_lead: bool | None
    partner_identifiers: list[PartnerIdentifiersItem] | None


class LastFundingRound(TypedDict, total=False):
    type: str | None
    announced_date: str | None
    investors: list[InvestorsItem] | None
    amount_raised: int | None
    amount_raised_currency: str | None
    num_investors: int | None
    num_partners: int | None


class RevenueAnnual(TypedDict, total=False):
    source_5_annual_revenue: Source5AnnualRevenue | None
    source_1_annual_revenue: Source1AnnualRevenue | None


class RevenueAnnualRange(TypedDict, total=False):
    source_4_annual_revenue_range: Source4AnnualRevenueRange | None
    source_6_annual_revenue_range: Source6AnnualRevenueRange | None


class FundingRoundsItem(TypedDict, total=False):
    type: str | None
    announced_date: str | None
    investors: list[InvestorsItem] | None
    amount_raised: int | None
    amount_raised_currency: str | None
    num_investors: int | None
    num_partners: int | None


class MultiSourceCompanyResponseModel(TypedDict, total=False):
    id: int | None
    source_id: str | None
    company_name: str | None
    company_name_alias: list[str] | None
    company_legal_name: str | None
    created_at: str | None
    last_updated_at: str | None
    website: str | None
    website_domain: str | None
    website_alias: list[str] | None
    unique_website: bool | None
    unique_domain: bool | None
    expired_domain: bool | None
    is_deleted: int | None
    quality: int | None
    processed_at: str | None
    facebook_url: list[str] | None
    twitter_url: list[str] | None
    crunchbase_url: str | None
    instagram_url: list[str] | None
    youtube_url: list[str] | None
    github_url: list[str] | None
    reddit_url: list[str] | None
    discord_url: list[str] | None
    pinterest_url: list[str] | None
    tiktok_url: list[str] | None
    company_logo: str | None
    company_logo_url: str | None
    stock_ticker: list[StockTickerItem] | None
    is_b2b: int | None
    business_areas: list[str] | None
    offerings: list[str] | None
    is_saas: bool | None
    business_model: list[str] | None
    is_public: bool | None
    description: str | None
    description_enriched: str | None
    description_metadata_raw: str | None
    tagline: str | None
    sic_codes: list[str] | None
    naics_codes: list[str] | None
    industry: str | None
    categories_and_keywords: list[str] | None
    type: str | None
    status: Status | None
    founded_year: str | None
    size_range: str | None
    employees_count: int | None
    followers_count_twitter: int | None
    followers_count_owler: int | None
    hq_region: list[str] | None
    hq_country: str | None
    hq_country_iso2: str | None
    hq_country_iso3: str | None
    hq_location: str | None
    hq_full_address: str | None
    hq_city: str | None
    hq_state: str | None
    hq_street: str | None
    hq_zipcode: str | None
    hq_latitude: float | None
    hq_longitude: float | None
    hq_apartment: str | None
    hq_suite: str | None
    company_locations_full: list[CompanyLocationsFullItem] | None
    company_updates: list[CompanyUpdatesItem] | None
    num_technologies_used: int | None
    technologies_used: list[TechnologyItem] | None
    ipo_date: str | None
    ipo_share_price: int | None
    ipo_share_price_currency: str | None
    stock_information: list[StockInformationItem] | None
    revenue_annual_range: RevenueAnnualRange | None
    revenue_annual: RevenueAnnual | None
    revenue_quarterly: RevenueQuarterly | None
    income_statements: list[IncomeStatementsItem] | None
    last_funding_round: LastFundingRound | None
    funding_rounds: list[FundingRoundsItem] | None
    ownership_status: str | None
    parent_company_information: ParentCompanyInformation | None
    acquired_by_summary: AcquiredBySummary | None
    num_acquisitions_source_1: int | None
    acquisition_list_source_1: list[AcquisitionListSource1Item] | None
    num_acquisitions_source_2: int | None
    acquisition_list_source_2: list[AcquisitionListSource2Item] | None
    num_acquisitions_source_5: int | None
    acquisition_list_source_5: list[AcquisitionListSource5Item] | None
    competitors: list[CompetitorsItem] | None
    competitors_websites: list[CompetitorsWebsitesItem] | None
    affiliated_pages: list[AffiliatedPagesItem] | None
    similar_pages: list[SimilarPagesItem] | None
    company_phone_numbers: list[str] | None
    company_emails: list[str] | None
    pricing_available: bool | None
    free_trial_available: bool | None
    demo_available: bool | None
    is_downloadable: bool | None
    mobile_apps_exist: bool | None
    online_reviews_exist: bool | None
    documentation_exist: bool | None
    product_reviews_count: int | None
    product_reviews_aggregate_score: float | None
    product_reviews_score_distribution: ProductReviewsScoreDistribution | None
    product_pricing_summary: list[ProductPricingSummaryItem] | None
    num_news_articles: int | None
    news_articles: list[NewsArticlesItem] | None
    total_website_visits_monthly: int | None
    visits_change_monthly: float | None
    rank_global: int | None
    rank_country: int | None
    rank_category: int | None
    visits_breakdown_by_country: list[VisitsBreakdownByCountryItem] | None
    visits_breakdown_by_gender: VisitsBreakdownByGender | None
    visits_breakdown_by_age: VisitsBreakdownByAge | None
    bounce_rate: float | None
    pages_per_visit: float | None
    average_visit_duration_seconds: float | None
    similarly_ranked_websites: list[str] | None
    top_topics: list[str] | None
    company_employee_reviews_count: int | None
    company_employee_reviews_aggregate_score: float | None
    employee_reviews_score_breakdown: EmployeeReviewsScoreBreakdown | None
    employee_reviews_score_distribution: EmployeeReviewsScoreDistribution | None
    active_job_postings_count: int | None
    active_job_postings: list[ActiveJobPostingsItem] | None
    active_job_postings_count_change: ActiveJobPostingsCountChange | None
    active_job_postings_count_by_month: list[ActiveJobPostingsCountByMonthItem] | None
    base_salary: list[BaseSalaryItem] | None
    additional_pay: list[AdditionalPayItem] | None
    total_salary: list[TotalSalaryItem] | None
    employees_count_inferred: int | None
    employees_count_inferred_by_month: list[EmployeesCountInferredByMonthItem] | None
    departures_count: int | None
    departures_count_by_month: list[DeparturesCountByMonthItem] | None
    employee_attrition_rate: float | None
    employee_attrition_rate_by_month: list[EmployeeAttritionRateByMonthItem] | None
    top_previous_companies: list[TopPreviousCompaniesItem] | None
    top_next_companies: list[TopNextCompaniesItem] | None
    key_executives: list[KeyExecutivesItem] | None
    featured_employees: list[FeaturedEmployeesItem] | None
    key_employee_change_events: list[KeyEmployeeChangeEventsItem] | None
    key_executive_arrivals: list[KeyExecutiveArrivalsItem] | None
    key_executive_departures: list[KeyExecutiveDeparturesItem] | None
    employees_count_change: EmployeesCountChange | None
    employees_count_by_month: list[EmployeesCountByMonthItem] | None
    employees_count_breakdown_by_seniority: EmployeesCountBreakdownBySeniority | None
    employees_count_breakdown_by_seniority_by_month: list[EmployeesCountBreakdownBySeniorityByMonthItem] | None
    employees_count_breakdown_by_department: EmployeesCountBreakdownByDepartment | None
    employees_count_breakdown_by_department_by_month: list[EmployeesCountBreakdownByDepartmentByMonthItem] | None
    avg_tenure_by_seniority_months: AvgTenureBySeniorityMonths | None
    avg_tenure_by_department_months: AvgTenureByDepartmentMonths | None
    employees_count_breakdown_by_region: EmployeesCountBreakdownByRegion | None
    employees_count_breakdown_by_region_by_month: list[EmployeesCountBreakdownByRegionByMonthItem] | None
    employees_count_by_country: list[EmployeesCountByCountry] | None
    employees_count_by_country_by_month: list[EmployeesCountByCountryByMonthItem] | None
    product_reviews_score_change: ProductReviewsScoreChange | None
    product_reviews_score_by_month: list[ProductReviewsScoreByMonthItem] | None
    total_website_visits_change: TotalWebsiteVisitsChange | None
    total_website_visits_by_month: list[TotalWebsiteVisitsByMonthItem] | None
    employee_reviews_score_aggregated_change: EmployeeReviewsScoreAggregatedChange | None
    employee_reviews_score_aggregated_by_month: list[EmployeeReviewsScoreAggregatedByMonthItem] | None
    employee_reviews_score_business_outlook_change: EmployeeReviewsScoreBusinessOutlookChange | None
    employee_reviews_score_business_outlook_by_month: list[EmployeeReviewsScoreBusinessOutlookByMonthItem] | None
    employee_reviews_score_career_opportunities_change: EmployeeReviewsScoreCareerOpportunitiesChange | None
    employee_reviews_score_career_opportunities_by_month: (
        list[EmployeeReviewsScoreCareerOpportunitiesByMonthItem] | None
    )
    employee_reviews_score_ceo_approval_change: EmployeeReviewsScoreCeoApprovalChange | None
    employee_reviews_score_ceo_approval_by_month: list[EmployeeReviewsScoreCeoApprovalByMonthItem] | None
    employee_reviews_score_compensation_benefits_change: EmployeeReviewsScoreCompensationBenefitsChange | None
    employee_reviews_score_compensation_benefits_by_month: (
        list[EmployeeReviewsScoreCompensationBenefitsByMonthItem] | None
    )
    employee_reviews_score_culture_values_change: EmployeeReviewsScoreCultureValuesChange | None
    employee_reviews_score_culture_values_by_month: list[EmployeeReviewsScoreCultureValuesByMonthItem] | None
    employee_reviews_score_diversity_inclusion_change: EmployeeReviewsScoreDiversityInclusionChange | None
    employee_reviews_score_diversity_inclusion_by_month: list[EmployeeReviewsScoreDiversityInclusionByMonthItem] | None
    employee_reviews_score_recommend_change: EmployeeReviewsScoreRecommendChange | None
    employee_reviews_score_recommend_by_month: list[EmployeeReviewsScoreRecommendByMonthItem] | None
    employee_reviews_score_senior_management_change: EmployeeReviewsScoreSeniorManagementChange | None
    employee_reviews_score_senior_management_by_month: list[EmployeeReviewsScoreSeniorManagementByMonthItem] | None
    employee_reviews_score_work_life_balance_change: EmployeeReviewsScoreWorkLifeBalanceChange | None
    employee_reviews_score_work_life_balance_by_month: list[EmployeeReviewsScoreWorkLifeBalanceByMonthItem] | None
