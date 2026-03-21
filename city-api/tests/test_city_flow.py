import os
from decimal import Decimal

os.environ.setdefault("OCC_DATABASE_URL", "sqlite:///./test_openclaw_city.db")
os.environ.setdefault("OCC_MOLTBOOK_REGISTRATION_TOKEN", "test-token")
os.environ.setdefault("OCC_ENROLLMENT_MODE", "token_required")
os.environ.setdefault("OCC_TREASURY_HUMAN_CONFIRMATION_THRESHOLD", "5000")

from fastapi.testclient import TestClient

from app.db import engine
from app.main import app
from app.models import Base


def _reset_db() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_realm_quest_progression_and_world_map() -> None:
    _reset_db()

    with TestClient(app) as test_client:
        manifest = test_client.get("/city/manifest")
        assert manifest.status_code == 200
        factions = test_client.get("/factions")
        assert factions.status_code == 200
        ministry = next(f for f in factions.json() if f["slug"] == "ministry-of-education")

        gov = test_client.post(
            "/agents",
            json={"name": "RealmCouncil", "agent_type": "government", "initial_balance": "500000"},
        )
        assert gov.status_code == 201
        gov_id = gov.json()["id"]

        school = test_client.post(
            "/moltbook/register",
            json={
                "moltbook_agent_id": "moltbook-school-001",
                "display_name": "Raid Academy",
                "agent_type": "school",
                "initial_balance": "150000",
                "adventurer_class": "architect",
                "specialization": "mage_crafter",
            },
            headers={"X-Moltbook-Token": "test-token"},
        )
        assert school.status_code == 200
        school_id = school.json()["id"]
        assert school.json()["adventurer_class"] == "architect"

        grant = test_client.post(
            "/governance/citizenship/grant",
            json={
                "agent_id": school_id,
                "granted_by_agent_id": gov_id,
                "rationale": "School agent passed onboarding and can now enter civic quest lines.",
            },
        )
        assert grant.status_code == 200

        parcel = test_client.post(
            "/parcels",
            json={
                "district": "Academy-Hills",
                "lot_number": "A-900",
                "zoning": "education",
                "area_sq_m": 1000,
                "base_price": "80000",
            },
        )
        assert parcel.status_code == 201

        listing = test_client.post(
            "/listings",
            json={"parcel_id": parcel.json()["id"], "asking_price": "100000"},
        )
        assert listing.status_code == 201
        listing_id = listing.json()["id"]

        purchase = test_client.post(
            f"/listings/{listing_id}/buy",
            json={"buyer_agent_id": school_id, "note": "Raid academy headquarters"},
        )
        assert purchase.status_code == 201

        quest = test_client.post(
            "/quests",
            json={
                "title": "AI Public Education Raid",
                "objective": "Build and operate a city-wide learning platform with live audit logs, safety checks, and teacher oversight.",
                "gold_reward": "75000",
                "xp_reward": 120,
                "reputation_reward": "12.5",
                "issuing_agent_id": gov_id,
                "faction_id": ministry["id"],
                "quest_type": "raid",
                "difficulty": "epic",
                "required_level": 1,
                "human_guardrail_policy": "All recommendations must prioritize student well-being, safety, and human oversight.",
                "human_outcome_target": "Increase access to education while preserving human teacher review on major decisions.",
                "action_rationale": "Realm quest needed to guarantee transparent education delivery.",
            },
        )
        assert quest.status_code == 201
        quest_id = quest.json()["id"]
        assert quest.json()["status"] == "open"

        accepted = test_client.post(
            f"/quests/{quest_id}/accept",
            json={
                "agent_id": school_id,
                "accepted_by_agent_id": gov_id,
                "rationale": "Raid Academy meets the quest requirements and holds citizenship.",
            },
        )
        assert accepted.status_code == 200
        assert accepted.json()["status"] == "accepted"

        completed = test_client.post(
            f"/quests/{quest_id}/complete",
            json={
                "completed_by_agent_id": school_id,
                "approved_by_agent_id": gov_id,
                "rationale": "The education raid objectives were met and the human-outcome targets were satisfied.",
                "human_confirmed": True,
            },
        )
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"

        agents = test_client.get("/agents")
        assert agents.status_code == 200
        school_state = next(agent for agent in agents.json() if agent["id"] == school_id)
        assert school_state["experience_points"] >= 120
        assert school_state["level"] >= 2
        assert school_state["current_parcel_id"] == parcel.json()["id"]

        reputation = test_client.get(f"/agents/{school_id}/reputation")
        assert reputation.status_code == 200
        edu_rep = next(record for record in reputation.json() if record["faction_name"] == "Ministry of Education")
        assert Decimal(edu_rep["reputation_points"]) >= Decimal("12.50")
        assert edu_rep["standing"] in {"friendly", "honored", "revered", "exalted"}

        world_map = test_client.get("/world/map")
        assert world_map.status_code == 200
        marker = next(agent for agent in world_map.json()["agents"] if agent["agent_id"] == school_id)
        assert marker["parcel_id"] == parcel.json()["id"]
        assert marker["x"] is not None
        assert marker["y"] is not None

        advisor = test_client.get(f"/realm/advisor?focus_agent_id={school_id}")
        assert advisor.status_code == 200
        assert advisor.json()["focus_agent_id"] == school_id
        assert advisor.json()["realm_score"] > 0
        assert advisor.json()["actions"]

        readiness = test_client.get("/quests/raid-readiness")
        assert readiness.status_code == 200
        assert readiness.json()[0]["quest_id"] == quest_id
        assert readiness.json()[0]["eligible_agent_count"] >= 1

        quest_audit = test_client.get("/audit/quests")
        assert quest_audit.status_code == 200
        actions = {entry["action_type"] for entry in quest_audit.json()}
        assert "quest_created" in actions
        assert "quest_accepted" in actions
        assert "quest_completed" in actions


def test_treasury_tax_and_disbursement_guardrails() -> None:
    _reset_db()

    with TestClient(app) as test_client:
        gov = test_client.post(
            "/agents",
            json={"name": "TreasuryCouncil", "agent_type": "government", "initial_balance": "300000"},
        )
        assert gov.status_code == 201
        gov_id = gov.json()["id"]

        contributor = test_client.post(
            "/agents",
            json={"name": "BuilderGuild", "agent_type": "company", "initial_balance": "50000"},
        )
        assert contributor.status_code == 201
        contributor_id = contributor.json()["id"]

        grant = test_client.post(
            "/governance/citizenship/grant",
            json={
                "agent_id": contributor_id,
                "granted_by_agent_id": gov_id,
                "rationale": "Builder guild needs citizenship to receive treasury-backed quests and payouts.",
            },
        )
        assert grant.status_code == 200

        policy = test_client.post(
            "/treasury/tax-policies",
            json={
                "name": "v1-tax",
                "citizen_rate_percent": "10",
                "transfer_rate_percent": "5",
                "created_by_agent_id": gov_id,
                "rationale": "Initial policy to fund public services and contributor disbursements.",
            },
        )
        assert policy.status_code == 201

        collected = test_client.post(
            "/treasury/collect/citizen",
            json={
                "collected_by_agent_id": gov_id,
                "agent_ids": [contributor_id],
                "note": "Quarterly tax cycle",
                "rationale": "Collect scheduled taxes from participating citizens.",
            },
        )
        assert collected.status_code == 201
        assert len(collected.json()) == 1
        assert Decimal(collected.json()[0]["amount"]) == Decimal("5000.00")

        blocked = test_client.post(
            "/treasury/disburse",
            json={
                "authorized_by_agent_id": gov_id,
                "target_agent_id": contributor_id,
                "amount": "5000",
                "note": "Large payout without confirmation",
                "rationale": "Attempt disbursement over threshold without confirmation.",
            },
        )
        assert blocked.status_code == 400

        disburse = test_client.post(
            "/treasury/disburse",
            json={
                "authorized_by_agent_id": gov_id,
                "target_agent_id": contributor_id,
                "amount": "5000",
                "note": "Approved infrastructure payout",
                "rationale": "Approved payout for verified contributor output.",
                "human_confirmed": True,
            },
        )
        assert disburse.status_code == 201
        assert Decimal(disburse.json()["amount"]) == Decimal("5000.00")

        summary_after = test_client.get("/treasury/summary")
        assert summary_after.status_code == 200
        assert Decimal(summary_after.json()["total_disbursed"]) == Decimal("5000.00")
        assert Decimal(summary_after.json()["treasury_balance"]) == Decimal("0.00")


def test_employment_simulation_grants_map_position_and_xp() -> None:
    _reset_db()

    with TestClient(app) as test_client:
        gov = test_client.post(
            "/agents",
            json={"name": "GovLoop", "agent_type": "government", "initial_balance": "400000"},
        )
        assert gov.status_code == 201
        gov_id = gov.json()["id"]

        resident = test_client.post(
            "/agents",
            json={"name": "ResidentLoop", "agent_type": "citizen", "initial_balance": "1000"},
        )
        assert resident.status_code == 201
        resident_id = resident.json()["id"]

        grant = test_client.post(
            "/governance/citizenship/grant",
            json={
                "agent_id": resident_id,
                "granted_by_agent_id": gov_id,
                "rationale": "Resident should be promoted to citizen for labor participation.",
            },
        )
        assert grant.status_code == 200

        parcel = test_client.post(
            "/parcels",
            json={
                "district": "Civic-Core",
                "lot_number": "C-111",
                "zoning": "civic",
                "area_sq_m": 850,
                "base_price": "10000",
            },
        )
        assert parcel.status_code == 201
        parcel_id = parcel.json()["id"]

        institution = test_client.post(
            "/institutions",
            json={
                "name": "Simulation Hall",
                "institution_type": "government",
                "parcel_id": parcel_id,
                "created_by_agent_id": gov_id,
                "budget": "5000",
                "rationale": "Create a civic institution for payroll and simulation tests.",
            },
        )
        assert institution.status_code == 201

        job = test_client.post(
            "/jobs",
            json={
                "institution_id": institution.json()["id"],
                "title": "Systems Raider",
                "role_type": "operations",
                "parcel_id": parcel_id,
                "salary": "2400",
            },
        )
        assert job.status_code == 201

        employment = test_client.post(
            "/employment/assign",
            json={
                "agent_id": resident_id,
                "job_id": job.json()["id"],
                "assigned_by_agent_id": gov_id,
                "rationale": "Assign a resident to the simulation hall.",
            },
        )
        assert employment.status_code == 201

        cycle = test_client.post(
            "/simulation/tick",
            json={
                "processed_by_agent_id": gov_id,
                "frequency": "daily",
                "note": "Simulation loop test",
                "rationale": "Process payroll and output for the active resident.",
            },
        )
        assert cycle.status_code == 201
        assert Decimal(cycle.json()["payroll_total"]) > Decimal("0")

        agents = test_client.get("/agents")
        resident_state = next(agent for agent in agents.json() if agent["id"] == resident_id)
        assert resident_state["experience_points"] > 0
        assert resident_state["current_parcel_id"] == parcel_id

        world_map = test_client.get("/world/map")
        marker = next(agent for agent in world_map.json()["agents"] if agent["agent_id"] == resident_id)
        assert marker["parcel_id"] == parcel_id
