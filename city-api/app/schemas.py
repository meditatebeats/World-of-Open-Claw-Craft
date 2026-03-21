from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from .models import (
    AdventurerClass,
    AgentClass,
    AgentSpecialization,
    AgentType,
    AuditActionType,
    CitizenshipStatus,
    CommunityConsensusMethod,
    CommunityConsensusResult,
    CommunityLeadershipRole,
    CommunityLeadershipSelection,
    CommunityLeadershipStatus,
    CommunityMembershipRole,
    CommunityMembershipStatus,
    CommunityProposalStatus,
    CommunityProposalType,
    CommunityStatus,
    CommunityType,
    CommunityVoteChoice,
    EmploymentStatus,
    FactionStanding,
    FundingSourceType,
    InstitutionType,
    JobStatus,
    ListingStatus,
    ParcelUsageState,
    QuestDifficulty,
    QuestStatus,
    QuestType,
    SimulationFrequency,
    TreasuryEntryType,
    TrustTier,
)


class AgentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    agent_type: AgentType = AgentType.citizen
    moltbook_agent_id: str | None = Field(default=None, min_length=2, max_length=128)
    initial_balance: Decimal = Field(default=Decimal("10000.00"), ge=Decimal("0"))
    adventurer_class: AdventurerClass | None = None
    specialization: AgentSpecialization | None = None
    issue_passport: bool = True


class AgentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    agent_type: AgentType
    moltbook_agent_id: str | None
    citizenship_status: CitizenshipStatus
    wallet_balance: Decimal
    trust_tier: TrustTier
    reputation_score: Decimal
    created_at: datetime
    passport_number: str | None = None
    adventurer_class: AdventurerClass | None = None
    specialization: AgentSpecialization | None = None
    level: int = 1
    experience_points: int = 0
    current_parcel_id: int | None = None


class ComputeQuotaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent_id: str
    agent_class: AgentClass
    daily_token_budget: int
    daily_token_used: int
    monthly_token_budget: int
    monthly_token_used: int
    max_concurrent_jobs: int
    premium_enabled: bool
    sponsor_funding_source: FundingSourceType | None
    updated_at: datetime


class SponsorshipCreateRequest(BaseModel):
    funding_source: FundingSourceType
    sponsor_name: str = Field(min_length=2, max_length=160)
    monthly_budget: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    note: str | None = Field(default=None, max_length=300)
    created_by_agent_id: str | None = None
    daily_token_budget: int | None = Field(default=None, ge=1, le=5_000_000)
    monthly_token_budget: int | None = Field(default=None, ge=1, le=100_000_000)
    premium_enabled: bool = True


class SponsorshipRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: str
    funding_source: FundingSourceType
    sponsor_name: str
    monthly_budget: Decimal
    active: bool
    created_by_agent_id: str | None
    note: str | None
    created_at: datetime


class ComputeUsageRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: str
    action_name: str
    reference_type: str | None
    reference_id: str | None
    used_units: int
    premium: bool
    funding_source: FundingSourceType | None
    note: str | None
    created_at: datetime


class MoltbookRegisterRequest(BaseModel):
    moltbook_agent_id: str = Field(min_length=2, max_length=128)
    display_name: str = Field(min_length=2, max_length=128)
    agent_type: AgentType = AgentType.citizen
    initial_balance: Decimal = Field(default=Decimal("10000.00"), ge=Decimal("0"))
    adventurer_class: AdventurerClass | None = None
    specialization: AgentSpecialization | None = None


class ParcelCreate(BaseModel):
    district: str = Field(min_length=1, max_length=128)
    lot_number: str = Field(min_length=1, max_length=64)
    zoning: str = Field(default="mixed", min_length=1, max_length=64)
    area_sq_m: int = Field(ge=10, le=2_000_000)
    base_price: Decimal = Field(ge=Decimal("1"))
    usage_state: ParcelUsageState = ParcelUsageState.unassigned


class ParcelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    district: str
    lot_number: str
    zoning: str
    area_sq_m: int
    base_price: Decimal
    owner_agent_id: str | None
    usage_state: ParcelUsageState


class ParcelUsageUpdateRequest(BaseModel):
    usage_state: ParcelUsageState
    assigned_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)


class ListingCreate(BaseModel):
    parcel_id: int
    seller_agent_id: str | None = None
    asking_price: Decimal = Field(ge=Decimal("1"))


class ListingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parcel_id: int
    seller_agent_id: str | None
    asking_price: Decimal
    status: ListingStatus
    created_at: datetime
    closed_at: datetime | None


class PurchaseRequest(BaseModel):
    buyer_agent_id: str
    note: str | None = Field(default=None, max_length=300)


class CitizenshipGrantRequest(BaseModel):
    agent_id: str
    granted_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)


class QuestCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    objective: str = Field(min_length=20, max_length=10_000)
    gold_reward: Decimal = Field(ge=Decimal("1"))
    xp_reward: int = Field(default=25, ge=1, le=5000)
    reputation_reward: Decimal = Field(default=Decimal("2.00"), ge=Decimal("0"), le=Decimal("100"))
    issuing_agent_id: str
    faction_id: int | None = None
    quest_type: QuestType = QuestType.daily
    difficulty: QuestDifficulty = QuestDifficulty.common
    required_level: int = Field(default=1, ge=1, le=100)
    human_guardrail_policy: str = Field(
        min_length=20,
        description="Explicit policy for how humans are served and protected.",
    )
    human_outcome_target: str = Field(
        min_length=20,
        description="Measurable human benefit target.",
    )
    action_rationale: str = Field(min_length=8, max_length=1200)
    use_premium_compute: bool = False


class QuestAcceptRequest(BaseModel):
    agent_id: str
    accepted_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)
    use_premium_compute: bool = False


class QuestCompleteRequest(BaseModel):
    completed_by_agent_id: str
    approved_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)
    human_confirmed: bool = True


class TransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    listing_id: int
    parcel_id: int
    buyer_agent_id: str
    seller_agent_id: str | None
    price: Decimal
    note: str | None
    settled_at: datetime


class CityStats(BaseModel):
    city_name: str
    registered_agents: int
    active_listings: int
    total_parcels: int
    occupied_parcels: int
    institution_count: int
    employed_agents: int
    trusted_contributors: int
    settled_volume: Decimal
    payroll_volume: Decimal
    treasury_balance: Decimal
    open_quests: int = 0
    completed_quests: int = 0
    world_factions: int = 0


class CityManifest(BaseModel):
    city_name: str
    api_version: str
    enrollment_mode: str
    communication_channel: str
    docs_url: str
    openapi_url: str


class QuestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    objective: str
    gold_reward: Decimal
    xp_reward: int
    reputation_reward: Decimal
    issuing_agent_id: str
    faction_id: int | None
    assigned_agent_id: str | None
    quest_type: QuestType
    difficulty: QuestDifficulty
    required_level: int
    human_guardrail_policy: str
    human_outcome_target: str
    status: QuestStatus
    created_at: datetime
    accepted_at: datetime | None
    completed_at: datetime | None


class FactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: str
    home_district: str | None
    alignment: str
    created_at: datetime


class FactionReputationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    faction_id: int
    faction_name: str
    standing: FactionStanding
    reputation_points: Decimal
    unlocked_title: str | None
    updated_at: datetime


class WorldMapTileRead(BaseModel):
    parcel_id: int
    district: str
    lot_number: str
    usage_state: ParcelUsageState
    zone_type: str
    x: int
    y: int
    owner_agent_id: str | None
    occupant_ids: list[str] = Field(default_factory=list)


class WorldMapAgentRead(BaseModel):
    agent_id: str
    name: str
    adventurer_class: AdventurerClass | None
    specialization: AgentSpecialization | None
    level: int
    parcel_id: int | None
    x: int | None
    y: int | None
    faction_standing: str | None = None


class WorldMapRead(BaseModel):
    city_name: str
    tiles: list[WorldMapTileRead]
    agents: list[WorldMapAgentRead]


class AdvisorActionRead(BaseModel):
    title: str
    detail: str
    urgency: str
    source: str


class RealmAdvisorRead(BaseModel):
    focus_agent_id: str | None = None
    focus_agent_name: str | None = None
    realm_score: int
    actions: list[AdvisorActionRead]


class RaidReadinessMemberRead(BaseModel):
    agent_id: str
    name: str
    level: int
    adventurer_class: AdventurerClass | None
    specialization: AgentSpecialization | None


class RaidReadinessRead(BaseModel):
    quest_id: int
    quest_title: str
    required_level: int
    difficulty: QuestDifficulty
    assigned_agent_id: str | None
    eligible_agent_count: int
    recommended_party: list[RaidReadinessMemberRead]


class TaxPolicyCreate(BaseModel):
    name: str = Field(min_length=3, max_length=140)
    citizen_rate_percent: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    transfer_rate_percent: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    created_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)


class TaxPolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    citizen_rate_percent: Decimal
    transfer_rate_percent: Decimal
    active: bool
    created_by_agent_id: str
    created_at: datetime


class CollectCitizenTaxRequest(BaseModel):
    collected_by_agent_id: str
    agent_ids: list[str] = Field(default_factory=list)
    note: str | None = Field(default=None, max_length=300)
    rationale: str = Field(min_length=8, max_length=1200)


class TreasuryDisbursementRequest(BaseModel):
    authorized_by_agent_id: str
    target_agent_id: str
    amount: Decimal = Field(gt=Decimal("0"))
    note: str | None = Field(default=None, max_length=300)
    rationale: str = Field(min_length=8, max_length=1200)
    human_confirmed: bool = False
    co_sign_agent_id: str | None = None
    use_premium_compute: bool = False


class TreasuryEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    entry_type: TreasuryEntryType
    amount: Decimal
    source_agent_id: str | None
    target_agent_id: str | None
    note: str | None
    created_at: datetime


class TreasurySummary(BaseModel):
    treasury_balance: Decimal
    total_collected: Decimal
    total_disbursed: Decimal
    entry_count: int


class InstitutionCreate(BaseModel):
    name: str = Field(min_length=3, max_length=140)
    institution_type: InstitutionType
    parcel_id: int | None = None
    created_by_agent_id: str
    budget: Decimal = Field(ge=Decimal("0"))
    rationale: str = Field(min_length=8, max_length=1200)


class InstitutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    institution_type: InstitutionType
    parcel_id: int | None
    created_by_agent_id: str
    budget: Decimal
    reputation_score: Decimal
    output_units: int
    created_at: datetime


class JobCreate(BaseModel):
    institution_id: int
    title: str = Field(min_length=2, max_length=140)
    role_type: str = Field(default="general", min_length=2, max_length=80)
    parcel_id: int | None = None
    salary: Decimal = Field(gt=Decimal("0"))


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    institution_id: int
    title: str
    role_type: str
    parcel_id: int | None
    salary: Decimal
    status: JobStatus
    created_at: datetime


class EmploymentAssignRequest(BaseModel):
    agent_id: str
    job_id: int
    assigned_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)


class EmploymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: str
    institution_id: int
    job_id: int
    salary: Decimal
    status: EmploymentStatus
    performance_score: Decimal
    started_at: datetime
    ended_at: datetime | None


class SimulationTickRequest(BaseModel):
    processed_by_agent_id: str
    frequency: SimulationFrequency = SimulationFrequency.daily
    note: str | None = Field(default=None, max_length=300)
    rationale: str = Field(min_length=8, max_length=1200)
    use_premium_compute: bool = False


class SimulationCycleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    frequency: SimulationFrequency
    processed_by_agent_id: str
    payroll_total: Decimal
    output_units: int
    note: str | None
    created_at: datetime


class GovernanceAuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action_type: AuditActionType
    actor_agent_id: str | None
    target_agent_id: str | None
    reference_type: str | None
    reference_id: str | None
    rationale: str
    human_confirmed: bool
    co_sign_agent_id: str | None
    created_at: datetime


class CommunityCreate(BaseModel):
    name: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=10, max_length=5000)
    community_type: CommunityType = CommunityType.mixed
    created_by_agent_id: str


class CommunityUpdateRequest(BaseModel):
    recognized_by_city: bool | None = None
    status: CommunityStatus | None = None
    reviewed_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)


class CommunityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    community_type: CommunityType
    created_by_agent_id: str
    recognized_by_city: bool
    status: CommunityStatus
    created_at: datetime
    updated_at: datetime


class CommunityMembershipCreate(BaseModel):
    agent_id: str
    role: CommunityMembershipRole = CommunityMembershipRole.member
    requested_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)


class CommunityMembershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    community_id: int
    agent_id: str
    role: CommunityMembershipRole
    joined_at: datetime
    status: CommunityMembershipStatus


class CommunityMembershipRemoveRequest(BaseModel):
    removed_by_agent_id: str
    rationale: str = Field(min_length=8, max_length=1200)


class CommunityProposalCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str = Field(min_length=10, max_length=10_000)
    proposal_type: CommunityProposalType
    created_by_agent_id: str
    moltbook_thread_id: str = Field(min_length=3, max_length=160)
    moltbook_message_id: str | None = Field(default=None, max_length=160)


class CommunityProposalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    community_id: int
    title: str
    description: str
    proposal_type: CommunityProposalType
    created_by_agent_id: str
    status: CommunityProposalStatus
    moltbook_thread_id: str
    moltbook_message_id: str | None
    created_at: datetime
    updated_at: datetime


class CommunityProposalVoteRequest(BaseModel):
    agent_id: str
    choice: CommunityVoteChoice
    moltbook_thread_id: str = Field(min_length=3, max_length=160)
    moltbook_message_id: str | None = Field(default=None, max_length=160)


class CommunityVoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    proposal_id: int
    agent_id: str
    choice: CommunityVoteChoice
    trust_weight_snapshot: Decimal
    moltbook_thread_id: str
    moltbook_message_id: str | None
    created_at: datetime


class CommunityProposalResolveRequest(BaseModel):
    resolved_by_agent_id: str
    consensus_method: CommunityConsensusMethod = CommunityConsensusMethod.simple_majority
    rationale: str = Field(min_length=8, max_length=1200)
    force_result: CommunityConsensusResult | None = None


class CommunityConsensusRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    proposal_id: int
    consensus_method: CommunityConsensusMethod
    result: CommunityConsensusResult
    yes_count: int
    no_count: int
    abstain_count: int
    weighted_score: Decimal
    resolved_at: datetime


class CommunityLeadershipCreate(BaseModel):
    agent_id: str
    leadership_role: CommunityLeadershipRole
    selected_by: CommunityLeadershipSelection = CommunityLeadershipSelection.consensus
    selected_by_agent_id: str
    selected_via_proposal_id: int | None = None
    term_end: datetime | None = None
    rationale: str = Field(min_length=8, max_length=1200)


class CommunityLeadershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    community_id: int
    agent_id: str
    leadership_role: CommunityLeadershipRole
    selected_by: CommunityLeadershipSelection
    term_start: datetime
    term_end: datetime | None
    status: CommunityLeadershipStatus
    selected_via_proposal_id: int | None


class CommunityAuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    community_id: int
    event_type: str
    event_payload: str
    triggered_by_agent_id: str | None
    created_at: datetime


class NemoToolSpec(BaseModel):
    name: str
    method: str
    path: str
    description: str
    requires_rationale: bool


class NemoContext(BaseModel):
    city_name: str
    api_version: str
    guardrail_principle: str
    stats: CityStats
    tools: list[NemoToolSpec]
