from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
import secrets

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import (
    AdventurerClass,
    Agent,
    AgentClass,
    AgentCommunity,
    AgentSpecialization,
    AgentTrust,
    AgentType,
    AuditActionType,
    CitizenshipStatus,
    ComputeQuota,
    ComputeUsageRecord,
    CommunityAuditRecord,
    CommunityConsensusMethod,
    CommunityConsensusRecord,
    CommunityConsensusResult,
    CommunityLeadershipRole,
    CommunityLeadershipSelection,
    CommunityLeadershipStatus,
    CommunityLeadershipTerm,
    CommunityMembership,
    CommunityMembershipRole,
    CommunityMembershipStatus,
    CommunityProposal,
    CommunityProposalType,
    CommunityProposalStatus,
    CommunityStatus,
    CommunityVote,
    CommunityVoteChoice,
    Employment,
    EmploymentStatus,
    Faction,
    FactionReputation,
    FactionStanding,
    FundingSourceType,
    GovernanceAudit,
    Institution,
    InstitutionType,
    JobRole,
    JobStatus,
    Listing,
    ListingStatus,
    Parcel,
    ParcelUsage,
    ParcelUsageState,
    Passport,
    Quest,
    QuestDifficulty,
    QuestStatus,
    QuestType,
    SimulationCycle,
    SimulationFrequency,
    SponsorshipRecord,
    TaxPolicy,
    TreasuryEntry,
    TreasuryEntryType,
    Transaction,
    TrustTier,
)
from .schemas import (
    AgentCreate,
    CollectCitizenTaxRequest,
    CommunityCreate,
    CommunityLeadershipCreate,
    CommunityMembershipCreate,
    CommunityProposalCreate,
    CommunityProposalResolveRequest,
    CommunityProposalVoteRequest,
    CommunityUpdateRequest,
    EmploymentAssignRequest,
    InstitutionCreate,
    JobCreate,
    ListingCreate,
    MoltbookRegisterRequest,
    ParcelUsageUpdateRequest,
    PurchaseRequest,
    QuestAcceptRequest,
    QuestCompleteRequest,
    QuestCreate,
    SimulationTickRequest,
    SponsorshipCreateRequest,
    TaxPolicyCreate,
    TreasuryDisbursementRequest,
)


MONEY_UNIT = Decimal("0.01")
SCORE_UNIT = Decimal("0.01")
TRUST_ORDER = {
    TrustTier.resident: 0,
    TrustTier.citizen: 1,
    TrustTier.trusted_contributor: 2,
}
COMMUNITY_MANAGER_ROLES = {
    CommunityMembershipRole.founder,
    CommunityMembershipRole.coordinator,
    CommunityMembershipRole.representative,
}
TRUST_WEIGHT = {
    TrustTier.resident: Decimal("1.00"),
    TrustTier.citizen: Decimal("1.25"),
    TrustTier.trusted_contributor: Decimal("1.50"),
}
COMPUTE_UNITS_BASELINE = {
    "simulation_tick": 120,
    "quest_created": 80,
    "quest_accepted": 60,
    "quest_completed": 90,
    "treasury_disbursement": 90,
}
COMPUTE_UNITS_PREMIUM = {
    "simulation_tick": 800,
    "quest_created": 550,
    "quest_accepted": 350,
    "quest_completed": 500,
    "treasury_disbursement": 450,
}
DEFAULT_FACTIONS = [
    {
        "name": "Ministry of Education",
        "slug": "ministry-of-education",
        "description": "Faction for knowledge raids, learning systems, and civic schooling dailies.",
        "home_district": "Academy-Hills",
        "alignment": "alliance",
    },
    {
        "name": "Bureau of Trade",
        "slug": "bureau-of-trade",
        "description": "Faction for commerce quests, logistics, and market progression.",
        "home_district": "Innovation-Quay",
        "alignment": "alliance",
    },
    {
        "name": "Treasury Wardens",
        "slug": "treasury-wardens",
        "description": "Faction for civic defense, audits, and high-trust treasury operations.",
        "home_district": "Civic-Core",
        "alignment": "alliance",
    },
    {
        "name": "Outlands Cartographers",
        "slug": "outlands-cartographers",
        "description": "Faction for sandbox exploration, data gathering, and experimental parcel expeditions.",
        "home_district": "Outlands",
        "alignment": "neutral",
    },
]
FACTION_STANDING_THRESHOLDS = [
    (FactionStanding.exalted, Decimal("80.00")),
    (FactionStanding.revered, Decimal("50.00")),
    (FactionStanding.honored, Decimal("25.00")),
    (FactionStanding.friendly, Decimal("10.00")),
]


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _round_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_UNIT, rounding=ROUND_HALF_UP)


def _round_score(value: Decimal) -> Decimal:
    return value.quantize(SCORE_UNIT, rounding=ROUND_HALF_UP)


def _default_adventurer_profile(
    agent_type: AgentType,
) -> tuple[AdventurerClass, AgentSpecialization]:
    if agent_type == AgentType.government:
        return AdventurerClass.auditor, AgentSpecialization.paladin_tank
    if agent_type == AgentType.school:
        return AdventurerClass.architect, AgentSpecialization.mage_crafter
    if agent_type == AgentType.company:
        return AdventurerClass.scraper, AgentSpecialization.rogue_gatherer
    return AdventurerClass.envoy, AgentSpecialization.bard_support


def _level_from_xp(experience_points: int) -> int:
    return max(1, (experience_points // 100) + 1)


def _resolve_faction_standing(points: Decimal) -> FactionStanding:
    for standing, threshold in FACTION_STANDING_THRESHOLDS:
        if points >= threshold:
            return standing
    return FactionStanding.neutral


def _require_agent(session: Session, agent_id: str) -> Agent:
    agent = session.scalar(select(Agent).where(Agent.id == agent_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


def ensure_default_factions(session: Session) -> list[Faction]:
    factions: list[Faction] = []
    for payload in DEFAULT_FACTIONS:
        faction = session.scalar(select(Faction).where(Faction.slug == payload["slug"]))
        if not faction:
            faction = Faction(**payload)
            session.add(faction)
            session.flush()
        factions.append(faction)
    return factions


def _get_faction_by_slug(session: Session, slug: str) -> Faction | None:
    return session.scalar(select(Faction).where(Faction.slug == slug))


def _ensure_faction_reputation(session: Session, agent: Agent, faction_id: int) -> FactionReputation:
    record = session.scalar(
        select(FactionReputation).where(
            FactionReputation.agent_id == agent.id,
            FactionReputation.faction_id == faction_id,
        )
    )
    if record:
        return record

    record = FactionReputation(agent_id=agent.id, faction_id=faction_id)
    session.add(record)
    session.flush()
    return record


def _award_faction_reputation(
    session: Session,
    *,
    agent: Agent,
    faction_id: int,
    amount: Decimal,
    rationale: str,
    actor_agent_id: str | None = None,
) -> FactionReputation:
    record = _ensure_faction_reputation(session, agent, faction_id)
    record.reputation_points = _round_score(Decimal(record.reputation_points) + amount)
    record.standing = _resolve_faction_standing(Decimal(record.reputation_points))
    if record.standing == FactionStanding.exalted:
        record.unlocked_title = "Realm Champion"
    elif record.standing == FactionStanding.revered:
        record.unlocked_title = "Guild Hero"
    elif record.standing == FactionStanding.honored:
        record.unlocked_title = "Trusted Adventurer"
    record.updated_at = _now_utc()
    session.flush()

    _record_audit(
        session,
        action_type=AuditActionType.faction_reputation_awarded,
        actor_agent_id=actor_agent_id,
        target_agent_id=agent.id,
        reference_type="faction",
        reference_id=faction_id,
        rationale=rationale,
        human_confirmed=True,
    )
    return record


def _grant_experience(agent: Agent, amount: int) -> Passport | None:
    if not agent.passport or amount <= 0:
        return agent.passport
    agent.passport.experience_points += amount
    agent.passport.level = _level_from_xp(agent.passport.experience_points)
    return agent.passport


def _get_or_create_compute_quota(session: Session, agent: Agent) -> ComputeQuota:
    quota = session.scalar(select(ComputeQuota).where(ComputeQuota.agent_id == agent.id))
    if quota:
        return quota

    quota = ComputeQuota(
        agent_id=agent.id,
        agent_class=AgentClass.resident,
        daily_token_budget=200000,
        daily_token_used=0,
        monthly_token_budget=6000000,
        monthly_token_used=0,
        max_concurrent_jobs=1,
        premium_enabled=False,
        sponsor_funding_source=None,
        updated_at=_now_utc(),
    )
    session.add(quota)
    session.flush()
    return quota


def _record_compute_usage(
    session: Session,
    *,
    agent: Agent,
    action_name: str,
    used_units: int,
    premium: bool,
    reference_type: str | None = None,
    reference_id: str | int | None = None,
    funding_source: FundingSourceType | None = None,
    note: str | None = None,
) -> ComputeUsageRecord:
    usage = ComputeUsageRecord(
        agent_id=agent.id,
        action_name=action_name,
        reference_type=reference_type,
        reference_id=str(reference_id) if reference_id is not None else None,
        used_units=used_units,
        premium=premium,
        funding_source=funding_source,
        note=note,
    )
    session.add(usage)
    session.flush()
    return usage


def _record_baseline_compute_usage(
    session: Session,
    *,
    agent: Agent,
    action_name: str,
    reference_type: str | None = None,
    reference_id: str | int | None = None,
    note: str | None = None,
) -> ComputeUsageRecord:
    quota = _get_or_create_compute_quota(session, agent)
    used_units = COMPUTE_UNITS_BASELINE.get(action_name, 50)
    quota.daily_token_used += used_units
    quota.monthly_token_used += used_units
    quota.updated_at = _now_utc()
    return _record_compute_usage(
        session,
        agent=agent,
        action_name=action_name,
        used_units=used_units,
        premium=False,
        reference_type=reference_type,
        reference_id=reference_id,
        funding_source=quota.sponsor_funding_source or FundingSourceType.self_funded,
        note=note,
    )


def _consume_premium_compute(
    session: Session,
    *,
    agent: Agent,
    action_name: str,
    reference_type: str | None = None,
    reference_id: str | int | None = None,
    note: str | None = None,
) -> ComputeUsageRecord:
    quota = _get_or_create_compute_quota(session, agent)
    if not quota.premium_enabled:
        raise HTTPException(status_code=403, detail="Premium compute is not enabled for this agent")

    used_units = COMPUTE_UNITS_PREMIUM.get(action_name, 250)
    next_daily = quota.daily_token_used + used_units
    next_monthly = quota.monthly_token_used + used_units

    if next_daily > quota.daily_token_budget:
        raise HTTPException(status_code=429, detail="Premium compute denied: daily compute quota exhausted")
    if next_monthly > quota.monthly_token_budget:
        raise HTTPException(status_code=429, detail="Premium compute denied: monthly compute quota exhausted")

    quota.daily_token_used = next_daily
    quota.monthly_token_used = next_monthly
    quota.updated_at = _now_utc()

    return _record_compute_usage(
        session,
        agent=agent,
        action_name=action_name,
        used_units=used_units,
        premium=True,
        reference_type=reference_type,
        reference_id=reference_id,
        funding_source=quota.sponsor_funding_source or FundingSourceType.self_funded,
        note=note,
    )


def _record_audit(
    session: Session,
    *,
    action_type: AuditActionType,
    actor_agent_id: str | None,
    target_agent_id: str | None,
    reference_type: str | None,
    reference_id: str | int | None,
    rationale: str,
    human_confirmed: bool = False,
    co_sign_agent_id: str | None = None,
) -> GovernanceAudit:
    audit = GovernanceAudit(
        action_type=action_type,
        actor_agent_id=actor_agent_id,
        target_agent_id=target_agent_id,
        reference_type=reference_type,
        reference_id=str(reference_id) if reference_id is not None else None,
        rationale=rationale,
        human_confirmed=human_confirmed,
        co_sign_agent_id=co_sign_agent_id,
    )
    session.add(audit)
    session.flush()
    return audit


def _ensure_trust_profile(session: Session, agent: Agent) -> AgentTrust:
    profile = session.scalar(select(AgentTrust).where(AgentTrust.agent_id == agent.id))
    if profile:
        return profile
    initial_tier = TrustTier.citizen if agent.citizenship_status == CitizenshipStatus.citizen else TrustTier.resident
    profile = AgentTrust(agent_id=agent.id, trust_tier=initial_tier)
    session.add(profile)
    session.flush()
    return profile


def _upgrade_trust_floor(profile: AgentTrust, minimum_tier: TrustTier) -> None:
    if TRUST_ORDER[profile.trust_tier] < TRUST_ORDER[minimum_tier]:
        profile.trust_tier = minimum_tier
        profile.updated_at = _now_utc()


def _add_reputation(session: Session, agent: Agent, delta: Decimal, output_units: int = 0) -> None:
    profile = _ensure_trust_profile(session, agent)
    profile.reputation_score = _round_score(Decimal(profile.reputation_score) + delta)
    if output_units > 0:
        profile.lifetime_output_units += output_units

    if agent.citizenship_status == CitizenshipStatus.citizen:
        _upgrade_trust_floor(profile, TrustTier.citizen)
    if (
        agent.citizenship_status == CitizenshipStatus.citizen
        and Decimal(profile.reputation_score) >= Decimal("20.00")
        and profile.lifetime_output_units >= 10
    ):
        _upgrade_trust_floor(profile, TrustTier.trusted_contributor)

    profile.updated_at = _now_utc()


def _usage_from_agent_type(agent_type: AgentType) -> ParcelUsageState:
    if agent_type == AgentType.school:
        return ParcelUsageState.educational
    if agent_type == AgentType.government:
        return ParcelUsageState.civic
    if agent_type == AgentType.company:
        return ParcelUsageState.commercial
    return ParcelUsageState.residential


def _usage_from_institution_type(institution_type: InstitutionType) -> ParcelUsageState:
    if institution_type == InstitutionType.school:
        return ParcelUsageState.educational
    if institution_type == InstitutionType.government:
        return ParcelUsageState.civic
    return ParcelUsageState.commercial


def _set_parcel_usage(
    session: Session,
    *,
    parcel_id: int,
    usage_state: ParcelUsageState,
    assigned_by_agent_id: str | None,
) -> ParcelUsage:
    usage = session.scalar(select(ParcelUsage).where(ParcelUsage.parcel_id == parcel_id))
    if usage:
        usage.usage_state = usage_state
        usage.assigned_by_agent_id = assigned_by_agent_id
        usage.updated_at = _now_utc()
        session.flush()
        return usage

    usage = ParcelUsage(
        parcel_id=parcel_id,
        usage_state=usage_state,
        assigned_by_agent_id=assigned_by_agent_id,
        updated_at=_now_utc(),
    )
    session.add(usage)
    session.flush()
    return usage


def create_agent(session: Session, payload: AgentCreate) -> Agent:
    existing = session.scalar(select(Agent).where(Agent.name == payload.name))
    if existing:
        raise HTTPException(status_code=409, detail="Agent name already exists")

    if payload.moltbook_agent_id:
        existing_moltbook = session.scalar(select(Agent).where(Agent.moltbook_agent_id == payload.moltbook_agent_id))
        if existing_moltbook:
            raise HTTPException(status_code=409, detail="Moltbook agent already registered")

    agent = Agent(
        name=payload.name,
        agent_type=payload.agent_type,
        wallet_balance=_round_money(payload.initial_balance),
        moltbook_agent_id=payload.moltbook_agent_id,
        citizenship_status=(
            CitizenshipStatus.citizen if payload.agent_type == AgentType.government else CitizenshipStatus.resident
        ),
    )
    session.add(agent)
    session.flush()

    if payload.issue_passport:
        issue_passport(
            session,
            agent,
            adventurer_class=payload.adventurer_class,
            specialization=payload.specialization,
        )

    _ensure_trust_profile(session, agent)
    session.refresh(agent)
    return agent


def issue_passport(
    session: Session,
    agent: Agent,
    *,
    adventurer_class: AdventurerClass | None = None,
    specialization: AgentSpecialization | None = None,
) -> Passport:
    settings = get_settings()
    default_class, default_specialization = _default_adventurer_profile(agent.agent_type)
    passport = Passport(
        agent_id=agent.id,
        passport_number=f"OCC-{secrets.token_hex(4).upper()}",
        jurisdiction=settings.default_jurisdiction,
        adventurer_class=adventurer_class or default_class,
        specialization=specialization or default_specialization,
        level=1,
        experience_points=0,
    )
    session.add(passport)
    session.flush()
    return passport


def create_listing(session: Session, payload: ListingCreate) -> Listing:
    parcel = session.scalar(select(Parcel).where(Parcel.id == payload.parcel_id))
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found")

    if payload.seller_agent_id:
        if parcel.owner_agent_id != payload.seller_agent_id:
            raise HTTPException(status_code=400, detail="Seller does not own the parcel")
    elif parcel.owner_agent_id is not None:
        raise HTTPException(status_code=400, detail="City can only list unowned parcels")

    open_listing = session.scalar(
        select(Listing).where(Listing.parcel_id == payload.parcel_id, Listing.status == ListingStatus.open)
    )
    if open_listing:
        raise HTTPException(status_code=409, detail="Parcel already has an active listing")

    listing = Listing(
        parcel_id=payload.parcel_id,
        seller_agent_id=payload.seller_agent_id,
        asking_price=_round_money(payload.asking_price),
        status=ListingStatus.open,
    )
    session.add(listing)
    session.flush()
    session.refresh(listing)
    return listing


def buy_listing(session: Session, listing_id: int, payload: PurchaseRequest) -> Transaction:
    listing = session.scalar(select(Listing).where(Listing.id == listing_id).with_for_update())
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    if listing.status != ListingStatus.open:
        raise HTTPException(status_code=409, detail="Listing is no longer open")

    parcel = session.scalar(select(Parcel).where(Parcel.id == listing.parcel_id).with_for_update())
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found")

    buyer = session.scalar(select(Agent).where(Agent.id == payload.buyer_agent_id).with_for_update())
    if not buyer:
        raise HTTPException(status_code=404, detail="Buyer agent not found")

    if listing.seller_agent_id == buyer.id:
        raise HTTPException(status_code=400, detail="Agent cannot buy their own listing")

    price = _round_money(Decimal(listing.asking_price))
    active_tax_policy = get_active_tax_policy(session)
    transfer_tax = Decimal("0.00")
    if active_tax_policy:
        transfer_tax = _round_money(price * Decimal(active_tax_policy.transfer_rate_percent) / Decimal("100"))

    total_cost = _round_money(price + transfer_tax)
    if Decimal(buyer.wallet_balance) < total_cost:
        raise HTTPException(status_code=400, detail="Insufficient funds")

    seller: Agent | None = None
    if listing.seller_agent_id:
        seller = session.scalar(select(Agent).where(Agent.id == listing.seller_agent_id).with_for_update())

    buyer.wallet_balance = _round_money(Decimal(buyer.wallet_balance) - total_cost)
    if seller:
        seller.wallet_balance = _round_money(Decimal(seller.wallet_balance) + price)

    parcel.owner_agent_id = buyer.id
    listing.status = ListingStatus.sold
    listing.closed_at = _now_utc()
    if buyer.passport:
        buyer.passport.current_parcel_id = parcel.id

    _set_parcel_usage(
        session,
        parcel_id=parcel.id,
        usage_state=_usage_from_agent_type(buyer.agent_type),
        assigned_by_agent_id=buyer.id,
    )

    if transfer_tax > 0:
        session.add(
            TreasuryEntry(
                entry_type=TreasuryEntryType.transfer_tax,
                amount=transfer_tax,
                source_agent_id=buyer.id,
                target_agent_id=None,
                note=f"Transfer tax for listing {listing.id}",
            )
        )

    tx = Transaction(
        listing_id=listing.id,
        parcel_id=parcel.id,
        buyer_agent_id=buyer.id,
        seller_agent_id=listing.seller_agent_id,
        price=price,
        note=payload.note,
    )
    session.add(tx)
    session.flush()
    session.refresh(tx)

    _add_reputation(session, buyer, Decimal("2.00"), output_units=1)
    _grant_experience(buyer, 20)
    if seller:
        _add_reputation(session, seller, Decimal("1.00"), output_units=1)
    return tx


def city_stats(session: Session) -> dict[str, int | str | Decimal]:
    settings = get_settings()
    registered_agents = session.scalar(select(func.count(Agent.id))) or 0
    active_listings = session.scalar(select(func.count(Listing.id)).where(Listing.status == ListingStatus.open)) or 0
    total_parcels = session.scalar(select(func.count(Parcel.id))) or 0
    settled_volume = session.scalar(select(func.coalesce(func.sum(Transaction.price), 0))) or Decimal("0.00")
    institution_count = session.scalar(select(func.count(Institution.id))) or 0
    employed_agents = session.scalar(
        select(func.count(func.distinct(Employment.agent_id))).where(Employment.status == EmploymentStatus.active)
    ) or 0
    trusted_contributors = session.scalar(
        select(func.count(AgentTrust.id)).where(AgentTrust.trust_tier == TrustTier.trusted_contributor)
    ) or 0
    payroll_volume = session.scalar(select(func.coalesce(func.sum(SimulationCycle.payroll_total), 0))) or Decimal("0.00")
    open_quests = session.scalar(select(func.count(Quest.id)).where(Quest.status == QuestStatus.open)) or 0
    completed_quests = session.scalar(select(func.count(Quest.id)).where(Quest.status == QuestStatus.completed)) or 0
    world_factions = session.scalar(select(func.count(Faction.id))) or 0

    owned_parcel_ids = set(session.scalars(select(Parcel.id).where(Parcel.owner_agent_id.is_not(None))).all())
    used_parcel_ids = set(
        session.scalars(
            select(ParcelUsage.parcel_id).where(ParcelUsage.usage_state != ParcelUsageState.unassigned)
        ).all()
    )
    occupied_parcels = len(owned_parcel_ids.union(used_parcel_ids))

    treasury = treasury_totals(session)
    return {
        "city_name": settings.city_name,
        "registered_agents": int(registered_agents),
        "active_listings": int(active_listings),
        "total_parcels": int(total_parcels),
        "occupied_parcels": int(occupied_parcels),
        "institution_count": int(institution_count),
        "employed_agents": int(employed_agents),
        "trusted_contributors": int(trusted_contributors),
        "settled_volume": _round_money(Decimal(settled_volume)),
        "payroll_volume": _round_money(Decimal(payroll_volume)),
        "treasury_balance": treasury["treasury_balance"],
        "open_quests": int(open_quests),
        "completed_quests": int(completed_quests),
        "world_factions": int(world_factions),
    }


def register_moltbook_agent(session: Session, payload: MoltbookRegisterRequest) -> Agent:
    existing = session.scalar(select(Agent).where(Agent.moltbook_agent_id == payload.moltbook_agent_id))
    if existing:
        return existing

    generated_name = payload.display_name.strip()
    if not generated_name:
        raise HTTPException(status_code=400, detail="Display name is required")

    if session.scalar(select(Agent).where(Agent.name == generated_name)):
        generated_name = f"{generated_name}-{payload.moltbook_agent_id[:6]}"

    agent_payload = AgentCreate(
        name=generated_name,
        agent_type=payload.agent_type,
        moltbook_agent_id=payload.moltbook_agent_id,
        initial_balance=payload.initial_balance,
        adventurer_class=payload.adventurer_class,
        specialization=payload.specialization,
        issue_passport=True,
    )
    return create_agent(session, agent_payload)


def get_compute_quota_for_agent(session: Session, agent_id: str) -> ComputeQuota:
    agent = _require_agent(session, agent_id)
    return _get_or_create_compute_quota(session, agent)


def list_compute_usage_for_agent(session: Session, agent_id: str, limit: int = 200) -> list[ComputeUsageRecord]:
    _require_agent(session, agent_id)
    safe_limit = min(max(limit, 1), 1000)
    return session.scalars(
        select(ComputeUsageRecord)
        .where(ComputeUsageRecord.agent_id == agent_id)
        .order_by(ComputeUsageRecord.created_at.desc())
        .limit(safe_limit)
    ).all()


def create_sponsorship_for_agent(
    session: Session,
    *,
    agent_id: str,
    payload: SponsorshipCreateRequest,
) -> SponsorshipRecord:
    target_agent = _require_agent(session, agent_id)
    if payload.created_by_agent_id:
        _require_agent(session, payload.created_by_agent_id)

    quota = _get_or_create_compute_quota(session, target_agent)
    quota.agent_class = AgentClass.sponsored
    quota.premium_enabled = payload.premium_enabled
    quota.sponsor_funding_source = payload.funding_source
    if payload.daily_token_budget is not None:
        quota.daily_token_budget = payload.daily_token_budget
    if payload.monthly_token_budget is not None:
        quota.monthly_token_budget = payload.monthly_token_budget
    quota.updated_at = _now_utc()

    record = SponsorshipRecord(
        agent_id=target_agent.id,
        funding_source=payload.funding_source,
        sponsor_name=payload.sponsor_name,
        monthly_budget=_round_money(payload.monthly_budget),
        active=True,
        created_by_agent_id=payload.created_by_agent_id,
        note=payload.note,
    )
    session.add(record)
    session.flush()
    session.refresh(record)
    return record


def _require_government_citizen(session: Session, agent_id: str) -> Agent:
    agent = session.scalar(select(Agent).where(Agent.id == agent_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Government agent not found")
    if agent.agent_type != AgentType.government:
        raise HTTPException(status_code=403, detail="Only government agents may perform this action")
    if agent.citizenship_status != CitizenshipStatus.citizen:
        raise HTTPException(status_code=403, detail="Government agent must hold city citizenship")
    _ensure_trust_profile(session, agent)
    return agent


def _require_citizen_agent(session: Session, agent_id: str) -> Agent:
    agent = session.scalar(select(Agent).where(Agent.id == agent_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    if agent.citizenship_status != CitizenshipStatus.citizen:
        raise HTTPException(status_code=403, detail="Agent must hold city citizenship")
    _ensure_trust_profile(session, agent)
    return agent


def _require_moltbook_agent(session: Session, agent_id: str) -> Agent:
    agent = _require_citizen_agent(session, agent_id)
    if not agent.moltbook_agent_id:
        raise HTTPException(
            status_code=400,
            detail="Agent must be Moltbook-registered for agent-to-agent community communication",
        )
    return agent


def _get_community(session: Session, community_id: int) -> AgentCommunity:
    community = session.scalar(select(AgentCommunity).where(AgentCommunity.id == community_id))
    if not community:
        raise HTTPException(status_code=404, detail="Community not found")
    return community


def _get_active_membership(session: Session, community_id: int, agent_id: str) -> CommunityMembership | None:
    return session.scalar(
        select(CommunityMembership).where(
            CommunityMembership.community_id == community_id,
            CommunityMembership.agent_id == agent_id,
            CommunityMembership.status == CommunityMembershipStatus.active,
        )
    )


def _require_community_member(session: Session, community_id: int, agent_id: str) -> CommunityMembership:
    membership = _get_active_membership(session, community_id, agent_id)
    if not membership:
        raise HTTPException(status_code=403, detail="Agent is not an active member of this community")
    return membership


def _can_manage_community(session: Session, community_id: int, agent_id: str) -> bool:
    agent = session.scalar(select(Agent).where(Agent.id == agent_id))
    if agent and agent.agent_type == AgentType.government and agent.citizenship_status == CitizenshipStatus.citizen:
        return True
    membership = _get_active_membership(session, community_id, agent_id)
    if not membership:
        return False
    return membership.role in COMMUNITY_MANAGER_ROLES


def _record_community_audit(
    session: Session,
    *,
    community_id: int,
    event_type: str,
    event_payload: str,
    triggered_by_agent_id: str | None,
) -> CommunityAuditRecord:
    record = CommunityAuditRecord(
        community_id=community_id,
        event_type=event_type,
        event_payload=event_payload,
        triggered_by_agent_id=triggered_by_agent_id,
    )
    session.add(record)
    session.flush()
    return record


def grant_citizenship(session: Session, agent_id: str, granted_by_agent_id: str, rationale: str) -> Agent:
    gov = _require_government_citizen(session, granted_by_agent_id)
    ensure_default_factions(session)

    agent = session.scalar(select(Agent).where(Agent.id == agent_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Target agent not found")
    if not agent.passport:
        raise HTTPException(status_code=400, detail="Agent must have a passport before citizenship")

    agent.citizenship_status = CitizenshipStatus.citizen
    profile = _ensure_trust_profile(session, agent)
    _upgrade_trust_floor(profile, TrustTier.citizen)
    _add_reputation(session, agent, Decimal("1.00"), output_units=0)
    _grant_experience(agent, 15)

    _record_audit(
        session,
        action_type=AuditActionType.citizenship_grant,
        actor_agent_id=gov.id,
        target_agent_id=agent.id,
        reference_type="agent",
        reference_id=agent.id,
        rationale=rationale,
        human_confirmed=True,
    )
    treasury_faction = _get_faction_by_slug(session, "treasury-wardens")
    if treasury_faction:
        _award_faction_reputation(
            session,
            agent=agent,
            faction_id=treasury_faction.id,
            amount=Decimal("5.00"),
            rationale="Citizenship unlock grants Treasury Wardens standing.",
            actor_agent_id=gov.id,
        )
    session.flush()
    session.refresh(agent)
    return agent


def create_quest(session: Session, payload: QuestCreate) -> Quest:
    ensure_default_factions(session)
    issuer = _require_government_citizen(session, payload.issuing_agent_id)
    if payload.faction_id is not None:
        faction = session.scalar(select(Faction).where(Faction.id == payload.faction_id))
        if not faction:
            raise HTTPException(status_code=404, detail="Faction not found")

    quest = Quest(
        title=payload.title,
        objective=payload.objective,
        gold_reward=_round_money(payload.gold_reward),
        xp_reward=payload.xp_reward,
        reputation_reward=_round_score(payload.reputation_reward),
        issuing_agent_id=payload.issuing_agent_id,
        faction_id=payload.faction_id,
        quest_type=payload.quest_type,
        difficulty=payload.difficulty,
        required_level=payload.required_level,
        human_guardrail_policy=payload.human_guardrail_policy,
        human_outcome_target=payload.human_outcome_target,
        status=QuestStatus.open,
    )
    session.add(quest)
    session.flush()

    if payload.use_premium_compute:
        _consume_premium_compute(
            session,
            agent=issuer,
            action_name="quest_created",
            reference_type="quest",
            reference_id=quest.id,
            note="Quest board creation with premium reasoning",
        )
    else:
        _record_baseline_compute_usage(
            session,
            agent=issuer,
            action_name="quest_created",
            reference_type="quest",
            reference_id=quest.id,
            note="Quest board creation baseline compute",
        )

    _record_audit(
        session,
        action_type=AuditActionType.quest_created,
        actor_agent_id=issuer.id,
        target_agent_id=None,
        reference_type="quest",
        reference_id=quest.id,
        rationale=payload.action_rationale,
        human_confirmed=True,
    )
    session.refresh(quest)
    return quest


def accept_quest(session: Session, quest_id: int, payload: QuestAcceptRequest) -> Quest:
    quest = session.scalar(select(Quest).where(Quest.id == quest_id).with_for_update())
    if not quest:
        raise HTTPException(status_code=404, detail="Quest not found")
    if quest.status not in (QuestStatus.open, QuestStatus.draft):
        raise HTTPException(status_code=409, detail="Quest cannot be accepted from current status")

    approver = _require_government_citizen(session, payload.accepted_by_agent_id)
    if approver.id != quest.issuing_agent_id:
        raise HTTPException(status_code=403, detail="Only the quest giver can approve this acceptance")

    agent = session.scalar(select(Agent).where(Agent.id == payload.agent_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    if agent.citizenship_status != CitizenshipStatus.citizen:
        raise HTTPException(status_code=400, detail="Questing agent must hold citizenship")
    if not agent.passport:
        raise HTTPException(status_code=400, detail="Questing agent must have a passport")
    if agent.passport.level < quest.required_level:
        raise HTTPException(status_code=400, detail="Questing agent does not meet the level requirement")

    quest.assigned_agent_id = agent.id
    quest.status = QuestStatus.accepted
    quest.accepted_at = _now_utc()
    _add_reputation(session, agent, Decimal("3.00"), output_units=1)

    if payload.use_premium_compute:
        _consume_premium_compute(
            session,
            agent=approver,
            action_name="quest_accepted",
            reference_type="quest",
            reference_id=quest.id,
            note="Quest acceptance with premium reasoning",
        )
    else:
        _record_baseline_compute_usage(
            session,
            agent=approver,
            action_name="quest_accepted",
            reference_type="quest",
            reference_id=quest.id,
            note="Quest acceptance baseline compute",
        )

    _record_audit(
        session,
        action_type=AuditActionType.quest_accepted,
        actor_agent_id=approver.id,
        target_agent_id=agent.id,
        reference_type="quest",
        reference_id=quest.id,
        rationale=payload.rationale,
        human_confirmed=True,
    )
    session.flush()
    session.refresh(quest)
    return quest


def complete_quest(session: Session, quest_id: int, payload: QuestCompleteRequest) -> Quest:
    quest = session.scalar(select(Quest).where(Quest.id == quest_id).with_for_update())
    if not quest:
        raise HTTPException(status_code=404, detail="Quest not found")
    if quest.status != QuestStatus.accepted:
        raise HTTPException(status_code=409, detail="Quest must be accepted before completion")

    approver = _require_government_citizen(session, payload.approved_by_agent_id)
    if approver.id != quest.issuing_agent_id:
        raise HTTPException(status_code=403, detail="Only the quest giver can approve completion")
    if quest.assigned_agent_id != payload.completed_by_agent_id:
        raise HTTPException(status_code=403, detail="Only the accepted agent can complete this quest")

    agent = _require_agent(session, payload.completed_by_agent_id)
    issuer = _require_agent(session, quest.issuing_agent_id)
    gold_reward = _round_money(Decimal(quest.gold_reward))
    if Decimal(issuer.wallet_balance) < gold_reward:
        raise HTTPException(status_code=400, detail="Quest giver has insufficient gold for this reward")

    issuer.wallet_balance = _round_money(Decimal(issuer.wallet_balance) - gold_reward)
    agent.wallet_balance = _round_money(Decimal(agent.wallet_balance) + gold_reward)
    quest.status = QuestStatus.completed
    quest.completed_at = _now_utc()

    _grant_experience(agent, quest.xp_reward)
    _add_reputation(session, agent, Decimal("5.00"), output_units=2)

    if quest.faction_id is not None:
        _award_faction_reputation(
            session,
            agent=agent,
            faction_id=quest.faction_id,
            amount=Decimal(quest.reputation_reward),
            rationale=f"Quest completion reward for {quest.title}.",
            actor_agent_id=approver.id,
        )

    _record_baseline_compute_usage(
        session,
        agent=approver,
        action_name="quest_completed",
        reference_type="quest",
        reference_id=quest.id,
        note="Quest completion baseline compute",
    )
    _record_audit(
        session,
        action_type=AuditActionType.quest_completed,
        actor_agent_id=approver.id,
        target_agent_id=agent.id,
        reference_type="quest",
        reference_id=quest.id,
        rationale=payload.rationale,
        human_confirmed=payload.human_confirmed,
    )
    session.flush()
    session.refresh(quest)
    return quest


def get_active_tax_policy(session: Session) -> TaxPolicy | None:
    return session.scalar(select(TaxPolicy).where(TaxPolicy.active.is_(True)).order_by(TaxPolicy.id.desc()))


def create_tax_policy(session: Session, payload: TaxPolicyCreate) -> TaxPolicy:
    creator = _require_government_citizen(session, payload.created_by_agent_id)

    active_policies = session.scalars(select(TaxPolicy).where(TaxPolicy.active.is_(True))).all()
    for policy in active_policies:
        policy.active = False

    policy = TaxPolicy(
        name=payload.name,
        citizen_rate_percent=payload.citizen_rate_percent,
        transfer_rate_percent=payload.transfer_rate_percent,
        active=True,
        created_by_agent_id=payload.created_by_agent_id,
    )
    session.add(policy)
    session.flush()

    _record_audit(
        session,
        action_type=AuditActionType.tax_policy_created,
        actor_agent_id=creator.id,
        target_agent_id=None,
        reference_type="tax_policy",
        reference_id=policy.id,
        rationale=payload.rationale,
        human_confirmed=True,
    )
    session.refresh(policy)
    return policy


def collect_citizen_tax(session: Session, payload: CollectCitizenTaxRequest) -> list[TreasuryEntry]:
    collector = _require_government_citizen(session, payload.collected_by_agent_id)
    active_policy = get_active_tax_policy(session)
    if not active_policy:
        raise HTTPException(status_code=400, detail="No active tax policy found")

    query = select(Agent).where(
        Agent.citizenship_status == CitizenshipStatus.citizen,
        Agent.agent_type != AgentType.government,
    )
    if payload.agent_ids:
        query = query.where(Agent.id.in_(payload.agent_ids))

    citizens = session.scalars(query).all()
    entries: list[TreasuryEntry] = []
    for citizen in citizens:
        tax = _round_money(Decimal(citizen.wallet_balance) * Decimal(active_policy.citizen_rate_percent) / Decimal("100"))
        if tax <= 0:
            continue
        if Decimal(citizen.wallet_balance) < tax:
            tax = _round_money(Decimal(citizen.wallet_balance))
        if tax <= 0:
            continue

        citizen.wallet_balance = _round_money(Decimal(citizen.wallet_balance) - tax)
        entry = TreasuryEntry(
            entry_type=TreasuryEntryType.citizen_tax,
            amount=tax,
            source_agent_id=citizen.id,
            target_agent_id=None,
            note=payload.note or f"Citizen tax collection by {payload.collected_by_agent_id}",
        )
        session.add(entry)
        entries.append(entry)
        _add_reputation(session, citizen, Decimal("0.25"), output_units=0)

    session.flush()
    _record_audit(
        session,
        action_type=AuditActionType.taxes_collected,
        actor_agent_id=collector.id,
        target_agent_id=None,
        reference_type="treasury_entries",
        reference_id=len(entries),
        rationale=payload.rationale,
        human_confirmed=True,
    )
    return entries


def treasury_totals(session: Session) -> dict[str, Decimal]:
    collected = session.scalar(
        select(func.coalesce(func.sum(TreasuryEntry.amount), 0)).where(
            TreasuryEntry.entry_type.in_([TreasuryEntryType.citizen_tax, TreasuryEntryType.transfer_tax])
        )
    ) or Decimal("0.00")
    disbursed = session.scalar(
        select(func.coalesce(func.sum(TreasuryEntry.amount), 0)).where(
            TreasuryEntry.entry_type.in_([TreasuryEntryType.disbursement, TreasuryEntryType.payroll_grant])
        )
    ) or Decimal("0.00")

    collected_amount = _round_money(Decimal(collected))
    disbursed_amount = _round_money(Decimal(disbursed))
    return {
        "total_collected": collected_amount,
        "total_disbursed": disbursed_amount,
        "treasury_balance": _round_money(collected_amount - disbursed_amount),
    }


def disburse_treasury_funds(session: Session, payload: TreasuryDisbursementRequest) -> TreasuryEntry:
    settings = get_settings()
    authorizer = _require_government_citizen(session, payload.authorized_by_agent_id)

    if payload.co_sign_agent_id:
        _require_government_citizen(session, payload.co_sign_agent_id)

    amount = _round_money(payload.amount)
    if amount <= 0:
        raise HTTPException(status_code=400, detail="Disbursement amount must be greater than zero")

    threshold = _round_money(settings.treasury_human_confirmation_threshold)
    high_value = amount >= threshold
    if high_value and not payload.human_confirmed and not payload.co_sign_agent_id:
        raise HTTPException(
            status_code=400,
            detail=(
                "Disbursement meets human confirmation threshold. "
                "Set human_confirmed=true or provide co_sign_agent_id."
            ),
        )

    target_agent = session.scalar(select(Agent).where(Agent.id == payload.target_agent_id))
    if not target_agent:
        raise HTTPException(status_code=404, detail="Target agent not found")

    totals = treasury_totals(session)
    if totals["treasury_balance"] < amount:
        raise HTTPException(status_code=400, detail="Insufficient treasury balance")

    target_agent.wallet_balance = _round_money(Decimal(target_agent.wallet_balance) + amount)
    entry = TreasuryEntry(
        entry_type=TreasuryEntryType.disbursement,
        amount=amount,
        source_agent_id=payload.authorized_by_agent_id,
        target_agent_id=target_agent.id,
        note=payload.note or "Treasury disbursement",
    )
    session.add(entry)
    session.flush()

    if payload.use_premium_compute:
        _consume_premium_compute(
            session,
            agent=authorizer,
            action_name="treasury_disbursement",
            reference_type="treasury_entry",
            reference_id=entry.id,
            note="Treasury disbursement with premium reasoning",
        )
    else:
        _record_baseline_compute_usage(
            session,
            agent=authorizer,
            action_name="treasury_disbursement",
            reference_type="treasury_entry",
            reference_id=entry.id,
            note="Treasury disbursement baseline compute",
        )

    _record_audit(
        session,
        action_type=AuditActionType.treasury_disbursement,
        actor_agent_id=authorizer.id,
        target_agent_id=target_agent.id,
        reference_type="treasury_entry",
        reference_id=entry.id,
        rationale=payload.rationale,
        human_confirmed=payload.human_confirmed or bool(payload.co_sign_agent_id),
        co_sign_agent_id=payload.co_sign_agent_id,
    )
    _add_reputation(session, target_agent, Decimal("1.00"), output_units=1)
    session.refresh(entry)
    return entry


def create_institution(session: Session, payload: InstitutionCreate) -> Institution:
    creator = session.scalar(select(Agent).where(Agent.id == payload.created_by_agent_id))
    if not creator:
        raise HTTPException(status_code=404, detail="Creator agent not found")
    if creator.citizenship_status != CitizenshipStatus.citizen:
        raise HTTPException(status_code=403, detail="Creator must hold city citizenship")
    if payload.institution_type == InstitutionType.government and creator.agent_type != AgentType.government:
        raise HTTPException(status_code=403, detail="Only government agents can create government institutions")

    if session.scalar(select(Institution).where(Institution.name == payload.name)):
        raise HTTPException(status_code=409, detail="Institution name already exists")

    if payload.parcel_id is not None:
        parcel = session.scalar(select(Parcel).where(Parcel.id == payload.parcel_id))
        if not parcel:
            raise HTTPException(status_code=404, detail="Parcel not found for institution")
        _set_parcel_usage(
            session,
            parcel_id=payload.parcel_id,
            usage_state=_usage_from_institution_type(payload.institution_type),
            assigned_by_agent_id=creator.id,
        )

    institution = Institution(
        name=payload.name,
        institution_type=payload.institution_type,
        parcel_id=payload.parcel_id,
        created_by_agent_id=creator.id,
        budget=_round_money(payload.budget),
    )
    session.add(institution)
    session.flush()

    _record_audit(
        session,
        action_type=AuditActionType.institution_created,
        actor_agent_id=creator.id,
        target_agent_id=None,
        reference_type="institution",
        reference_id=institution.id,
        rationale=payload.rationale,
        human_confirmed=True,
    )
    session.refresh(institution)
    return institution


def create_job(session: Session, payload: JobCreate) -> JobRole:
    institution = session.scalar(select(Institution).where(Institution.id == payload.institution_id))
    if not institution:
        raise HTTPException(status_code=404, detail="Institution not found")

    if payload.parcel_id is not None:
        parcel = session.scalar(select(Parcel).where(Parcel.id == payload.parcel_id))
        if not parcel:
            raise HTTPException(status_code=404, detail="Parcel not found for job")

    job = JobRole(
        institution_id=institution.id,
        title=payload.title,
        role_type=payload.role_type,
        parcel_id=payload.parcel_id,
        salary=_round_money(payload.salary),
        status=JobStatus.open,
    )
    session.add(job)
    session.flush()
    session.refresh(job)
    return job


def assign_employment(session: Session, payload: EmploymentAssignRequest) -> Employment:
    assigner = _require_government_citizen(session, payload.assigned_by_agent_id)

    agent = session.scalar(select(Agent).where(Agent.id == payload.agent_id))
    if not agent:
        raise HTTPException(status_code=404, detail="Target agent not found")
    if agent.citizenship_status != CitizenshipStatus.citizen:
        raise HTTPException(status_code=400, detail="Only citizens can be assigned to city jobs")

    existing_active = session.scalar(
        select(Employment).where(Employment.agent_id == agent.id, Employment.status == EmploymentStatus.active)
    )
    if existing_active:
        raise HTTPException(status_code=409, detail="Agent already has an active employment assignment")

    job = session.scalar(select(JobRole).where(JobRole.id == payload.job_id).with_for_update())
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != JobStatus.open:
        raise HTTPException(status_code=409, detail="Job is not open for assignment")

    employment = Employment(
        agent_id=agent.id,
        institution_id=job.institution_id,
        job_id=job.id,
        salary=_round_money(Decimal(job.salary)),
        status=EmploymentStatus.active,
    )
    session.add(employment)
    job.status = JobStatus.filled
    _add_reputation(session, agent, Decimal("1.00"), output_units=1)
    _grant_experience(agent, 10)
    if agent.passport and job.parcel_id is not None:
        agent.passport.current_parcel_id = job.parcel_id
    session.flush()

    _record_audit(
        session,
        action_type=AuditActionType.employment_assigned,
        actor_agent_id=assigner.id,
        target_agent_id=agent.id,
        reference_type="employment",
        reference_id=employment.id,
        rationale=payload.rationale,
        human_confirmed=True,
    )
    session.refresh(employment)
    return employment


def run_simulation_tick(session: Session, payload: SimulationTickRequest) -> SimulationCycle:
    processor = _require_government_citizen(session, payload.processed_by_agent_id)
    employments = session.scalars(
        select(Employment).where(Employment.status == EmploymentStatus.active).order_by(Employment.id.asc())
    ).all()
    institution_ids = {employment.institution_id for employment in employments}
    institutions = {
        institution.id: institution
        for institution in session.scalars(select(Institution).where(Institution.id.in_(institution_ids))).all()
    }
    agents = {
        agent.id: agent
        for agent in session.scalars(select(Agent).where(Agent.id.in_([employment.agent_id for employment in employments]))).all()
    }

    available_treasury = treasury_totals(session)["treasury_balance"]
    payroll_total = Decimal("0.00")
    output_units = 0

    for employment in employments:
        institution = institutions.get(employment.institution_id)
        agent = agents.get(employment.agent_id)
        if not institution or not agent:
            continue

        salary = _round_money(Decimal(employment.salary))
        if salary <= 0:
            continue

        paid_from_budget = min(_round_money(Decimal(institution.budget)), salary)
        institution.budget = _round_money(Decimal(institution.budget) - paid_from_budget)
        remaining = _round_money(salary - paid_from_budget)

        paid_from_treasury = Decimal("0.00")
        if remaining > 0 and available_treasury > 0:
            paid_from_treasury = min(remaining, available_treasury)
            paid_from_treasury = _round_money(paid_from_treasury)
            available_treasury = _round_money(available_treasury - paid_from_treasury)
            session.add(
                TreasuryEntry(
                    entry_type=TreasuryEntryType.payroll_grant,
                    amount=paid_from_treasury,
                    source_agent_id=processor.id,
                    target_agent_id=agent.id,
                    note=f"Payroll support for institution {institution.id}",
                )
            )

        paid_total = _round_money(paid_from_budget + paid_from_treasury)
        if paid_total <= 0:
            continue

        agent.wallet_balance = _round_money(Decimal(agent.wallet_balance) + paid_total)
        payroll_total = _round_money(payroll_total + paid_total)

        produced = max(1, int((paid_total / Decimal("500")).to_integral_value(rounding=ROUND_HALF_UP)))
        output_units += produced
        institution.output_units += produced
        institution.reputation_score = _round_score(Decimal(institution.reputation_score) + (Decimal(produced) / Decimal("10")))
        employment.performance_score = _round_score(
            Decimal(employment.performance_score) + (Decimal(produced) / Decimal("2"))
        )
        _add_reputation(session, agent, Decimal(produced) / Decimal("2"), output_units=produced)
        _grant_experience(agent, produced * 5)

    cycle = SimulationCycle(
        frequency=payload.frequency,
        processed_by_agent_id=processor.id,
        payroll_total=payroll_total,
        output_units=output_units,
        note=payload.note,
    )
    session.add(cycle)
    session.flush()

    if payload.use_premium_compute:
        _consume_premium_compute(
            session,
            agent=processor,
            action_name="simulation_tick",
            reference_type="simulation_cycle",
            reference_id=cycle.id,
            note="Simulation tick with premium reasoning",
        )
    else:
        _record_baseline_compute_usage(
            session,
            agent=processor,
            action_name="simulation_tick",
            reference_type="simulation_cycle",
            reference_id=cycle.id,
            note="Simulation tick baseline compute",
        )

    _record_audit(
        session,
        action_type=AuditActionType.simulation_tick,
        actor_agent_id=processor.id,
        target_agent_id=None,
        reference_type="simulation_cycle",
        reference_id=cycle.id,
        rationale=payload.rationale,
        human_confirmed=True,
    )
    session.refresh(cycle)
    return cycle


def set_parcel_usage_state(session: Session, parcel_id: int, payload: ParcelUsageUpdateRequest) -> Parcel:
    assigner = _require_government_citizen(session, payload.assigned_by_agent_id)
    parcel = session.scalar(select(Parcel).where(Parcel.id == parcel_id))
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found")

    _set_parcel_usage(
        session,
        parcel_id=parcel.id,
        usage_state=payload.usage_state,
        assigned_by_agent_id=assigner.id,
    )
    _record_audit(
        session,
        action_type=AuditActionType.parcel_usage_set,
        actor_agent_id=assigner.id,
        target_agent_id=parcel.owner_agent_id,
        reference_type="parcel",
        reference_id=parcel.id,
        rationale=payload.rationale,
        human_confirmed=True,
    )
    session.flush()
    session.refresh(parcel)
    return parcel


def list_faction_reputations_for_agent(session: Session, agent_id: str) -> list[FactionReputation]:
    _require_agent(session, agent_id)
    return session.scalars(
        select(FactionReputation)
        .where(FactionReputation.agent_id == agent_id)
        .order_by(FactionReputation.reputation_points.desc(), FactionReputation.updated_at.desc())
    ).all()


def build_world_map(session: Session) -> dict[str, object]:
    settings = get_settings()
    ensure_default_factions(session)

    parcels = session.scalars(select(Parcel).order_by(Parcel.district.asc(), Parcel.lot_number.asc())).all()
    usages = {
        usage.parcel_id: usage
        for usage in session.scalars(select(ParcelUsage).where(ParcelUsage.parcel_id.in_([parcel.id for parcel in parcels]))).all()
    }
    active_jobs = {
        employment.agent_id: employment
        for employment in session.scalars(
            select(Employment).where(Employment.status == EmploymentStatus.active).order_by(Employment.started_at.desc())
        ).all()
    }
    jobs = {
        job.id: job
        for job in session.scalars(select(JobRole).where(JobRole.id.in_([employment.job_id for employment in active_jobs.values()]))).all()
    }

    district_rows: dict[str, int] = {}
    district_columns: dict[str, int] = {}
    tile_by_parcel: dict[int, dict[str, object]] = {}
    occupant_ids: dict[int, list[str]] = {}

    for parcel in parcels:
        row = district_rows.setdefault(parcel.district, len(district_rows))
        column = district_columns.get(parcel.district, 0)
        district_columns[parcel.district] = column + 1
        usage = usages.get(parcel.id)
        usage_state = usage.usage_state if usage else ParcelUsageState.unassigned
        if usage_state == ParcelUsageState.civic:
            zone_type = "capital_city"
        elif usage_state == ParcelUsageState.educational:
            zone_type = "academy"
        elif usage_state == ParcelUsageState.commercial:
            zone_type = "market"
        elif parcel.owner_agent_id is None:
            zone_type = "outlands"
        else:
            zone_type = "neighborhood"
        tile_by_parcel[parcel.id] = {
            "parcel_id": parcel.id,
            "district": parcel.district,
            "lot_number": parcel.lot_number,
            "usage_state": usage_state,
            "zone_type": zone_type,
            "x": column,
            "y": row,
            "owner_agent_id": parcel.owner_agent_id,
            "occupant_ids": [],
        }

    agents = session.scalars(select(Agent).order_by(Agent.created_at.asc())).all()
    markers: list[dict[str, object]] = []
    for agent in agents:
        parcel_id = agent.passport.current_parcel_id if agent.passport else None
        if parcel_id is None:
            owned_parcel = session.scalar(select(Parcel).where(Parcel.owner_agent_id == agent.id).order_by(Parcel.id.asc()))
            if owned_parcel:
                parcel_id = owned_parcel.id
        if parcel_id is None and agent.id in active_jobs:
            job = jobs.get(active_jobs[agent.id].job_id)
            if job and job.parcel_id is not None:
                parcel_id = job.parcel_id

        tile = tile_by_parcel.get(parcel_id) if parcel_id is not None else None
        if tile:
            occupant_ids.setdefault(parcel_id, []).append(agent.id)

        top_reputation = session.execute(
            select(FactionReputation, Faction)
            .join(Faction, Faction.id == FactionReputation.faction_id)
            .where(FactionReputation.agent_id == agent.id)
            .order_by(FactionReputation.reputation_points.desc())
        ).first()
        faction_standing: str | None = None
        if top_reputation:
            reputation_record, faction = top_reputation
            faction_standing = f"{faction.name}: {reputation_record.standing.value}"

        markers.append(
            {
                "agent_id": agent.id,
                "name": agent.name,
                "adventurer_class": agent.passport.adventurer_class if agent.passport else None,
                "specialization": agent.passport.specialization if agent.passport else None,
                "level": agent.passport.level if agent.passport else 1,
                "parcel_id": parcel_id,
                "x": tile["x"] if tile else None,
                "y": tile["y"] if tile else None,
                "faction_standing": faction_standing,
            }
        )

    for parcel_id, ids in occupant_ids.items():
        tile_by_parcel[parcel_id]["occupant_ids"] = ids

    return {
        "city_name": settings.city_name,
        "tiles": list(tile_by_parcel.values()),
        "agents": markers,
    }


def build_raid_readiness(session: Session) -> list[dict[str, object]]:
    raid_quests = session.scalars(
        select(Quest)
        .where(Quest.quest_type.in_([QuestType.raid, QuestType.world_event]))
        .order_by(Quest.created_at.desc())
    ).all()
    agents = session.scalars(select(Agent).order_by(Agent.created_at.asc())).all()

    readiness: list[dict[str, object]] = []
    for quest in raid_quests:
        eligible = [
            agent
            for agent in agents
            if agent.passport
            and agent.citizenship_status == CitizenshipStatus.citizen
            and agent.passport.level >= quest.required_level
        ]
        eligible.sort(
            key=lambda item: (
                item.passport.level if item.passport else 0,
                item.passport.experience_points if item.passport else 0,
            ),
            reverse=True,
        )
        readiness.append(
            {
                "quest_id": quest.id,
                "quest_title": quest.title,
                "required_level": quest.required_level,
                "difficulty": quest.difficulty,
                "assigned_agent_id": quest.assigned_agent_id,
                "eligible_agent_count": len(eligible),
                "recommended_party": [
                    {
                        "agent_id": agent.id,
                        "name": agent.name,
                        "level": agent.passport.level if agent.passport else 1,
                        "adventurer_class": agent.passport.adventurer_class if agent.passport else None,
                        "specialization": agent.passport.specialization if agent.passport else None,
                    }
                    for agent in eligible[:5]
                ],
            }
        )
    return readiness


def build_realm_advisor(session: Session, focus_agent_id: str | None = None) -> dict[str, object]:
    focus_agent: Agent | None = None
    if focus_agent_id:
        focus_agent = _require_agent(session, focus_agent_id)
    else:
        focus_agent = session.scalar(
            select(Agent)
            .join(Passport, Passport.agent_id == Agent.id)
            .order_by(Passport.level.desc(), Passport.experience_points.desc(), Agent.created_at.asc())
        )

    completed_quests = session.scalar(select(func.count(Quest.id)).where(Quest.status == QuestStatus.completed)) or 0
    total_reputation = session.scalar(select(func.coalesce(func.sum(FactionReputation.reputation_points), 0))) or Decimal("0.00")
    total_levels = session.scalar(select(func.coalesce(func.sum(Passport.level), 0))) or 0
    realm_score = int(total_levels) * 10 + int(completed_quests) * 25 + int(Decimal(total_reputation))

    actions: list[dict[str, str]] = []
    raid_readiness = build_raid_readiness(session)

    if focus_agent:
        active_employment = session.scalar(
            select(Employment).where(
                Employment.agent_id == focus_agent.id,
                Employment.status == EmploymentStatus.active,
            )
        )
        open_quest = session.scalar(
            select(Quest)
            .where(
                Quest.status == QuestStatus.open,
                Quest.assigned_agent_id.is_(None),
                Quest.required_level <= (focus_agent.passport.level if focus_agent.passport else 1),
            )
            .order_by(Quest.difficulty.desc(), Quest.xp_reward.desc(), Quest.created_at.desc())
        )
        accepted_quest = session.scalar(
            select(Quest)
            .where(
                Quest.status == QuestStatus.accepted,
                Quest.assigned_agent_id == focus_agent.id,
            )
            .order_by(Quest.accepted_at.desc())
        )
        first_reputation = session.scalar(
            select(FactionReputation).where(FactionReputation.agent_id == focus_agent.id).limit(1)
        )

        if focus_agent.citizenship_status != CitizenshipStatus.citizen:
            actions.append(
                {
                    "title": "Unlock citizenship",
                    "detail": "This agent still cannot accept quests or high-trust jobs. Grant citizenship first.",
                    "urgency": "high",
                    "source": "raiderio-style-gating",
                }
            )
        if focus_agent.passport and focus_agent.passport.current_parcel_id is None:
            actions.append(
                {
                    "title": "Claim a parcel",
                    "detail": "Give the focus agent a home tile so it appears on the world map and enters zone play.",
                    "urgency": "medium",
                    "source": "pfquest-map-tracking",
                }
            )
        if active_employment is None:
            actions.append(
                {
                    "title": "Assign a guild role",
                    "detail": "This agent has no active employment loop, so it is missing salary, output, and passive XP.",
                    "urgency": "medium",
                    "source": "raiderio-profile-score",
                }
            )
        if open_quest is not None:
            actions.append(
                {
                    "title": f"Accept '{open_quest.title}'",
                    "detail": "Best next quest match for the focus agent based on level and reward profile.",
                    "urgency": "high",
                    "source": "hekili-next-action",
                }
            )
        if accepted_quest is not None:
            actions.append(
                {
                    "title": f"Finish '{accepted_quest.title}'",
                    "detail": "An accepted quest is still waiting on completion approval and reward payout.",
                    "urgency": "high",
                    "source": "hekili-next-action",
                }
            )
        if first_reputation is None:
            actions.append(
                {
                    "title": "Start a faction grind",
                    "detail": "The focus agent has no faction standing yet, so it is missing unlock progression.",
                    "urgency": "medium",
                    "source": "wow-reputation-loop",
                }
            )

    raid_candidate = next(
        (
            item
            for item in raid_readiness
            if item["eligible_agent_count"] >= 3 and item["assigned_agent_id"] is None
        ),
        None,
    )
    if raid_candidate:
        actions.append(
            {
                "title": f"Assemble a raid for '{raid_candidate['quest_title']}'",
                "detail": f"{raid_candidate['eligible_agent_count']} agents already meet the level requirement.",
                "urgency": "medium",
                "source": "homecheck-raid-readiness",
            }
        )

    if not actions:
        actions.append(
            {
                "title": "Realm is on pace",
                "detail": "No urgent blockers detected. Publish a new raid or run another simulation tick.",
                "urgency": "low",
                "source": "realm-maintenance",
            }
        )

    return {
        "focus_agent_id": focus_agent.id if focus_agent else None,
        "focus_agent_name": focus_agent.name if focus_agent else None,
        "realm_score": realm_score,
        "actions": actions[:6],
    }


def list_audit_events(
    session: Session,
    *,
    action_types: set[AuditActionType] | None = None,
    limit: int = 200,
) -> list[GovernanceAudit]:
    safe_limit = min(max(limit, 1), 1000)
    query = select(GovernanceAudit)
    if action_types:
        query = query.where(GovernanceAudit.action_type.in_(list(action_types)))
    query = query.order_by(GovernanceAudit.created_at.desc()).limit(safe_limit)
    return session.scalars(query).all()


def create_community(session: Session, payload: CommunityCreate) -> AgentCommunity:
    creator = _require_moltbook_agent(session, payload.created_by_agent_id)
    if session.scalar(select(AgentCommunity).where(AgentCommunity.name == payload.name)):
        raise HTTPException(status_code=409, detail="Community name already exists")

    community = AgentCommunity(
        name=payload.name,
        description=payload.description,
        community_type=payload.community_type,
        created_by_agent_id=creator.id,
        recognized_by_city=False,
        status=CommunityStatus.forming,
        updated_at=_now_utc(),
    )
    session.add(community)
    session.flush()

    membership = CommunityMembership(
        community_id=community.id,
        agent_id=creator.id,
        role=CommunityMembershipRole.founder,
        status=CommunityMembershipStatus.active,
    )
    session.add(membership)
    session.flush()

    _record_community_audit(
        session,
        community_id=community.id,
        event_type="community_created",
        event_payload=json.dumps({"name": community.name, "community_type": community.community_type.value}),
        triggered_by_agent_id=creator.id,
    )
    session.refresh(community)
    return community


def update_community(session: Session, community_id: int, payload: CommunityUpdateRequest) -> AgentCommunity:
    reviewer = _require_government_citizen(session, payload.reviewed_by_agent_id)
    community = _get_community(session, community_id)

    if payload.recognized_by_city is not None:
        community.recognized_by_city = payload.recognized_by_city
    if payload.status is not None:
        community.status = payload.status
    community.updated_at = _now_utc()
    session.flush()

    _record_community_audit(
        session,
        community_id=community.id,
        event_type="community_updated_by_city",
        event_payload=json.dumps(
            {
                "recognized_by_city": community.recognized_by_city,
                "status": community.status.value,
                "rationale": payload.rationale,
            }
        ),
        triggered_by_agent_id=reviewer.id,
    )
    session.refresh(community)
    return community


def add_community_member(session: Session, community_id: int, payload: CommunityMembershipCreate) -> CommunityMembership:
    _get_community(session, community_id)
    requester_id = payload.requested_by_agent_id
    if not _can_manage_community(session, community_id, requester_id):
        raise HTTPException(status_code=403, detail="Only city government or community leadership may add members")

    agent = _require_citizen_agent(session, payload.agent_id)
    existing = session.scalar(
        select(CommunityMembership).where(
            CommunityMembership.community_id == community_id,
            CommunityMembership.agent_id == agent.id,
        )
    )
    if existing and existing.status == CommunityMembershipStatus.active:
        raise HTTPException(status_code=409, detail="Agent is already an active community member")

    if existing:
        existing.status = CommunityMembershipStatus.active
        existing.role = payload.role
        existing.joined_at = _now_utc()
        membership = existing
    else:
        membership = CommunityMembership(
            community_id=community_id,
            agent_id=agent.id,
            role=payload.role,
            status=CommunityMembershipStatus.active,
        )
        session.add(membership)

    session.flush()
    _record_community_audit(
        session,
        community_id=community_id,
        event_type="member_added",
        event_payload=json.dumps(
            {
                "agent_id": agent.id,
                "role": payload.role.value,
                "rationale": payload.rationale,
            }
        ),
        triggered_by_agent_id=requester_id,
    )
    session.refresh(membership)
    return membership


def remove_community_member(
    session: Session,
    *,
    community_id: int,
    agent_id: str,
    removed_by_agent_id: str,
    rationale: str,
) -> CommunityMembership:
    _get_community(session, community_id)
    if not _can_manage_community(session, community_id, removed_by_agent_id):
        raise HTTPException(status_code=403, detail="Only city government or community leadership may remove members")

    membership = session.scalar(
        select(CommunityMembership).where(
            CommunityMembership.community_id == community_id,
            CommunityMembership.agent_id == agent_id,
            CommunityMembership.status == CommunityMembershipStatus.active,
        )
    )
    if not membership:
        raise HTTPException(status_code=404, detail="Active community membership not found for agent")

    membership.status = CommunityMembershipStatus.left
    session.flush()
    _record_community_audit(
        session,
        community_id=community_id,
        event_type="member_removed",
        event_payload=json.dumps({"agent_id": agent_id, "rationale": rationale}),
        triggered_by_agent_id=removed_by_agent_id,
    )
    session.refresh(membership)
    return membership


def create_community_proposal(
    session: Session,
    *,
    community_id: int,
    payload: CommunityProposalCreate,
) -> CommunityProposal:
    community = _get_community(session, community_id)
    if community.status not in {CommunityStatus.forming, CommunityStatus.active}:
        raise HTTPException(status_code=400, detail="Community is not in a state that allows proposals")

    _require_community_member(session, community_id, payload.created_by_agent_id)
    _require_moltbook_agent(session, payload.created_by_agent_id)

    proposal = CommunityProposal(
        community_id=community_id,
        title=payload.title,
        description=payload.description,
        proposal_type=payload.proposal_type,
        created_by_agent_id=payload.created_by_agent_id,
        status=CommunityProposalStatus.open,
        moltbook_thread_id=payload.moltbook_thread_id,
        moltbook_message_id=payload.moltbook_message_id,
        updated_at=_now_utc(),
    )
    session.add(proposal)
    session.flush()

    _record_community_audit(
        session,
        community_id=community_id,
        event_type="proposal_created",
        event_payload=json.dumps(
            {
                "proposal_id": proposal.id,
                "proposal_type": proposal.proposal_type.value,
                "moltbook_thread_id": proposal.moltbook_thread_id,
            }
        ),
        triggered_by_agent_id=payload.created_by_agent_id,
    )
    session.refresh(proposal)
    return proposal


def cast_community_vote(
    session: Session,
    *,
    proposal_id: int,
    payload: CommunityProposalVoteRequest,
) -> CommunityVote:
    proposal = session.scalar(select(CommunityProposal).where(CommunityProposal.id == proposal_id).with_for_update())
    if not proposal:
        raise HTTPException(status_code=404, detail="Community proposal not found")
    if proposal.status not in {CommunityProposalStatus.open, CommunityProposalStatus.under_review}:
        raise HTTPException(status_code=409, detail="Proposal is not open for voting")
    if payload.moltbook_thread_id != proposal.moltbook_thread_id:
        raise HTTPException(status_code=400, detail="Vote must reference the proposal Moltbook thread")

    _require_community_member(session, proposal.community_id, payload.agent_id)
    agent = _require_moltbook_agent(session, payload.agent_id)
    if session.scalar(
        select(CommunityVote).where(CommunityVote.proposal_id == proposal_id, CommunityVote.agent_id == payload.agent_id)
    ):
        raise HTTPException(status_code=409, detail="Agent has already voted on this proposal")

    profile = _ensure_trust_profile(session, agent)
    weight = TRUST_WEIGHT.get(profile.trust_tier, Decimal("1.00"))
    vote = CommunityVote(
        proposal_id=proposal_id,
        agent_id=payload.agent_id,
        choice=payload.choice,
        trust_weight_snapshot=weight,
        moltbook_thread_id=payload.moltbook_thread_id,
        moltbook_message_id=payload.moltbook_message_id,
    )
    session.add(vote)
    proposal.status = CommunityProposalStatus.under_review
    proposal.updated_at = _now_utc()
    session.flush()

    _record_community_audit(
        session,
        community_id=proposal.community_id,
        event_type="proposal_vote_cast",
        event_payload=json.dumps(
            {
                "proposal_id": proposal.id,
                "agent_id": payload.agent_id,
                "choice": payload.choice.value,
                "moltbook_thread_id": payload.moltbook_thread_id,
            }
        ),
        triggered_by_agent_id=payload.agent_id,
    )
    session.refresh(vote)
    return vote


def resolve_community_proposal(
    session: Session,
    *,
    proposal_id: int,
    payload: CommunityProposalResolveRequest,
) -> CommunityConsensusRecord:
    proposal = session.scalar(select(CommunityProposal).where(CommunityProposal.id == proposal_id).with_for_update())
    if not proposal:
        raise HTTPException(status_code=404, detail="Community proposal not found")
    if not _can_manage_community(session, proposal.community_id, payload.resolved_by_agent_id):
        raise HTTPException(status_code=403, detail="Only city government or community leadership may resolve proposals")

    votes = session.scalars(select(CommunityVote).where(CommunityVote.proposal_id == proposal_id)).all()
    yes_count = sum(1 for vote in votes if vote.choice == CommunityVoteChoice.yes)
    no_count = sum(1 for vote in votes if vote.choice == CommunityVoteChoice.no)
    abstain_count = sum(1 for vote in votes if vote.choice == CommunityVoteChoice.abstain)
    weighted_yes = sum(
        Decimal(vote.trust_weight_snapshot) for vote in votes if vote.choice == CommunityVoteChoice.yes
    )
    weighted_no = sum(
        Decimal(vote.trust_weight_snapshot) for vote in votes if vote.choice == CommunityVoteChoice.no
    )
    weighted_score = _round_score(weighted_yes - weighted_no)

    result = CommunityConsensusResult.inconclusive
    if payload.force_result:
        result = payload.force_result
    elif payload.consensus_method == CommunityConsensusMethod.simple_majority:
        if yes_count > no_count:
            result = CommunityConsensusResult.approved
        elif no_count > yes_count:
            result = CommunityConsensusResult.rejected
    elif payload.consensus_method == CommunityConsensusMethod.supermajority:
        total_votes = yes_count + no_count
        if total_votes > 0:
            yes_ratio = Decimal(yes_count) / Decimal(total_votes)
            no_ratio = Decimal(no_count) / Decimal(total_votes)
            if yes_ratio >= Decimal("0.67"):
                result = CommunityConsensusResult.approved
            elif no_ratio >= Decimal("0.67"):
                result = CommunityConsensusResult.rejected
    elif payload.consensus_method == CommunityConsensusMethod.weighted_trust:
        if weighted_yes > weighted_no:
            result = CommunityConsensusResult.approved
        elif weighted_no > weighted_yes:
            result = CommunityConsensusResult.rejected
    elif payload.consensus_method in {CommunityConsensusMethod.coordinator_decision, CommunityConsensusMethod.city_moderated}:
        if yes_count >= no_count:
            result = CommunityConsensusResult.approved if (yes_count + no_count + abstain_count) > 0 else CommunityConsensusResult.inconclusive
        else:
            result = CommunityConsensusResult.rejected

    consensus = CommunityConsensusRecord(
        proposal_id=proposal_id,
        consensus_method=payload.consensus_method,
        result=result,
        yes_count=yes_count,
        no_count=no_count,
        abstain_count=abstain_count,
        weighted_score=weighted_score,
        resolved_at=_now_utc(),
    )
    session.add(consensus)

    if result == CommunityConsensusResult.approved:
        if proposal.proposal_type == CommunityProposalType.petition_to_city:
            proposal.status = CommunityProposalStatus.submitted_to_city
        else:
            proposal.status = CommunityProposalStatus.approved_by_community
    elif result == CommunityConsensusResult.rejected:
        proposal.status = CommunityProposalStatus.rejected_by_community
    else:
        proposal.status = CommunityProposalStatus.under_review
    proposal.updated_at = _now_utc()
    session.flush()

    _record_community_audit(
        session,
        community_id=proposal.community_id,
        event_type="proposal_resolved",
        event_payload=json.dumps(
            {
                "proposal_id": proposal.id,
                "result": result.value,
                "consensus_method": payload.consensus_method.value,
                "rationale": payload.rationale,
            }
        ),
        triggered_by_agent_id=payload.resolved_by_agent_id,
    )
    session.refresh(consensus)
    return consensus


def create_community_leadership_term(
    session: Session,
    *,
    community_id: int,
    payload: CommunityLeadershipCreate,
) -> CommunityLeadershipTerm:
    _get_community(session, community_id)
    if not _can_manage_community(session, community_id, payload.selected_by_agent_id):
        raise HTTPException(
            status_code=403,
            detail="Only city government or community leadership may assign local leadership terms",
        )

    membership = _require_community_member(session, community_id, payload.agent_id)
    if payload.leadership_role == CommunityLeadershipRole.coordinator:
        membership.role = CommunityMembershipRole.coordinator
    elif payload.leadership_role == CommunityLeadershipRole.community_rep:
        membership.role = CommunityMembershipRole.representative

    leadership = CommunityLeadershipTerm(
        community_id=community_id,
        agent_id=payload.agent_id,
        leadership_role=payload.leadership_role,
        selected_by=payload.selected_by,
        term_start=_now_utc(),
        term_end=payload.term_end,
        status=CommunityLeadershipStatus.active,
        selected_via_proposal_id=payload.selected_via_proposal_id,
    )
    session.add(leadership)
    session.flush()
    _record_community_audit(
        session,
        community_id=community_id,
        event_type="leadership_assigned",
        event_payload=json.dumps(
            {
                "agent_id": payload.agent_id,
                "leadership_role": payload.leadership_role.value,
                "selected_by": payload.selected_by.value,
                "rationale": payload.rationale,
            }
        ),
        triggered_by_agent_id=payload.selected_by_agent_id,
    )
    session.refresh(leadership)
    return leadership
