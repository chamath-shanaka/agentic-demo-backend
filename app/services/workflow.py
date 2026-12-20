import json

from sqlalchemy.orm import Session

from app.models import Ticket

from app.agents.support_agents import (
    run_triage,
    run_investigation,
    run_resolution,
    InvestigationResult
)


# ==========================================
# INITIAL WORKFLOW: AGENT 1 -> AGENT 2
# ==========================================

async def run_initial_workflow(
    ticket: Ticket,
    db: Session
):

    try:

        # --------------------------
        # AGENT 1: TRIAGE
        # --------------------------

        print(f"[Workflow] Ticket {ticket.id}: Running Triage Agent")

        ticket.status = "TRIAGING"
        db.commit()

        triage = await run_triage(
            ticket.title,
            ticket.description
        )

        # Persist Agent 1's output
        ticket.triage_result = triage.model_dump_json()

        db.commit()

        print("[Workflow] Triage completed")


        # --------------------------
        # AGENT 2: INVESTIGATION
        # --------------------------

        print("[Workflow] Running Investigation Agent")

        ticket.status = "INVESTIGATING"
        db.commit()

        investigation = await run_investigation(
            ticket.title,
            ticket.description,
            triage
        )

        # Persist Agent 2's output
        ticket.investigation_result = investigation.model_dump_json()

        db.commit()

        print("[Workflow] Investigation completed")


        # --------------------------
        # HUMAN APPROVAL CHECKPOINT
        # --------------------------

        ticket.status = "AWAITING_APPROVAL"
        db.commit()

        print("[Workflow] Waiting for human approval")

        return ticket

    except Exception:

        ticket.status = "FAILED"
        db.commit()

        raise


# ==========================================
# FINAL WORKFLOW: HUMAN -> AGENT 3
# ==========================================

async def run_final_resolution(
    ticket: Ticket,
    db: Session
):

    if ticket.status != "AWAITING_APPROVAL":
        raise ValueError("Ticket has not been approved for resolution")

    try:

        print(f"[Workflow] Ticket {ticket.id}: Running Resolution Agent")

        ticket.status = "RESOLVING"
        db.commit()

        # Reconstruct the Pydantic object from the JSON saved in SQLite.

        investigation = InvestigationResult.model_validate_json(
            ticket.investigation_result
        )

        # Run Agent 3
        resolution = await run_resolution(
            ticket.title,
            ticket.description,
            investigation
        )

        # Persist Agent 3's output
        ticket.resolution_result = resolution.model_dump_json()

        ticket.status = "COMPLETED"
        db.commit()

        print("[Workflow] Ticket completed")

        return ticket

    except Exception:

        ticket.status = "FAILED"
        db.commit()

        raise
