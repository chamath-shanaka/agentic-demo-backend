import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy.orm import Session

from app.database import init_db, get_db
from app.models import Ticket
from app.schemas import TicketCreate, TicketResponse, ReviewDecision

from app.services.workflow import (
    run_initial_workflow,
    run_final_resolution
)


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Initialize database when the application starts
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="AI Support Desk",
    description="Multi-agent support ticket resolution system",
    version="1.0.0",
    lifespan=lifespan
)


# run front end on port 5173
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


def ticket_to_response(ticket: Ticket) -> TicketResponse:

    return TicketResponse(
        id=ticket.id,
        title=ticket.title,
        description=ticket.description,
        status=ticket.status,

        triage_result=(
            json.loads(ticket.triage_result)
            if ticket.triage_result else None
        ),

        investigation_result=(
            json.loads(ticket.investigation_result)
            if ticket.investigation_result else None
        ),

        resolution_result=(
            json.loads(ticket.resolution_result)
            if ticket.resolution_result else None
        ),

        approval_feedback=ticket.approval_feedback,
        created_at=ticket.created_at
    )



# -----------------------------
    # API ENDPOINTS
# -----------------------------

# post a new ticket and run the initial workflow (triage + investigation)
@app.post(
    "/api/tickets",
    response_model=TicketResponse,
    status_code=201
)
async def create_ticket(
    request: TicketCreate,
    db: Session = Depends(get_db)
):

    # Create the ticket
    ticket = Ticket(
        title=request.title,
        description=request.description,
        status="NEW"
    )

    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    # Execute Agent 1 and Agent 2
    try:

        await run_initial_workflow(ticket, db)

    except Exception:

        logger.exception("Initial agent workflow failed")

        raise HTTPException(
            status_code=502,
            detail="The AI workflow failed. Check backend logs."
        )

    return ticket_to_response(ticket)


# get all tickets
@app.get(
    "/api/tickets",
    response_model=list[TicketResponse]
)
def get_tickets(
    db: Session = Depends(get_db)
):

    tickets = (
        db.query(Ticket)
        .order_by(Ticket.id.desc())
        .all()
    )

    return [
        ticket_to_response(ticket)
        for ticket in tickets
    ]


# get a single ticket by ID
@app.get(
    "/api/tickets/{ticket_id}",
    response_model=TicketResponse
)
def get_ticket(
    ticket_id: int,
    db: Session = Depends(get_db)
):

    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    return ticket_to_response(ticket)


# approve a ticket and run the final resolution workflow (Agent 3)
@app.post(
    "/api/tickets/{ticket_id}/approve",
    response_model=TicketResponse
)
async def approve_ticket(
    ticket_id: int,
    decision: ReviewDecision,
    db: Session = Depends(get_db)
):

    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    # Enforce the approval checkpoint
    if ticket.status != "AWAITING_APPROVAL":
        raise HTTPException(
            status_code=409,
            detail="Ticket is not awaiting approval"
        )

    ticket.approval_feedback = decision.feedback
    db.commit()

    # Resume the workflow with Agent 3
    try:

        await run_final_resolution(ticket, db)

    except Exception:

        logger.exception("Resolution workflow failed")

        raise HTTPException(
            status_code=502,
            detail="Resolution agent failed. Check backend logs."
        )

    return ticket_to_response(ticket)


# reject a ticket and mark as rejected (not asking the AI to analyze again)
@app.post(
    "/api/tickets/{ticket_id}/reject",
    response_model=TicketResponse
)
def reject_ticket(
    ticket_id: int,
    decision: ReviewDecision,
    db: Session = Depends(get_db)
):

    ticket = db.query(Ticket).filter(
        Ticket.id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found"
        )

    if ticket.status != "AWAITING_APPROVAL":
        raise HTTPException(
            status_code=409,
            detail="Ticket is not awaiting approval"
        )

    ticket.status = "REJECTED"
    ticket.approval_feedback = decision.feedback

    db.commit()

    return ticket_to_response(ticket)
