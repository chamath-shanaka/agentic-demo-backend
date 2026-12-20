import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Ticket
from app.services import workflow

from app.agents.support_agents import (
    TriageResult,
    InvestigationResult,
    ResolutionResult
)


# ==========================================
# TEST DATABASE
# ==========================================

@pytest.fixture
def db():
    """
    Creates an isolated in-memory SQLite database
    for each test.
    """

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    Base.metadata.create_all(bind=engine)

    TestingSession = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False
    )

    session = TestingSession()

    yield session

    session.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


# ==========================================
# SAMPLE MOCK AGENT OUTPUTS
# ==========================================

def mock_triage_result():

    return TriageResult(
        category="Authentication",
        severity="high",
        summary="User is logged out after refreshing.",
        key_details=[
            "Using Chrome",
            "Started after the last update"
        ]
    )


def mock_investigation_result():

    return InvestigationResult(
        likely_causes=[
            "Session cookie configuration"
        ],
        recommended_solution=(
            "Inspect cookie persistence settings."
        ),
        evidence=[
            "Matching knowledge base article found."
        ],
        confidence=0.89
    )


def mock_resolution_result():

    return ResolutionResult(
        customer_response=(
            "Please inspect your session cookie settings."
        ),
        internal_notes=(
            "Likely session persistence issue."
        ),
        troubleshooting_steps=[
            "Inspect cookie expiration.",
            "Verify session persistence."
        ]
    )


# ==========================================
# TEST FIXTURE: SAMPLE TICKET
# ==========================================

@pytest.fixture
def ticket(db):

    ticket = Ticket(
        title="Session expires on refresh",
        description=(
            "My application logs me out whenever I refresh the page. "
            "It started happening after the latest update."
        ),
        status="NEW"
    )

    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    return ticket


# ==========================================
# TEST 1: INITIAL WORKFLOW
# ==========================================

@pytest.mark.asyncio
async def test_initial_workflow(
    db,
    ticket,
    monkeypatch
):

    execution_order = []

    # Mock Agent 1
    async def fake_triage(title, description):

        execution_order.append("triage")

        return mock_triage_result()

    # Mock Agent 2
    async def fake_investigation(
        title,
        description,
        triage_result
    ):

        execution_order.append("investigation")

        assert isinstance(triage_result, TriageResult)

        return mock_investigation_result()

    # Replace actual agent functions
    monkeypatch.setattr(
        workflow,
        "run_triage",
        fake_triage
    )

    monkeypatch.setattr(
        workflow,
        "run_investigation",
        fake_investigation
    )

    # Execute workflow
    result = await workflow.run_initial_workflow(
        ticket,
        db
    )

    # Verify execution order
    assert execution_order == [
        "triage",
        "investigation"
    ]

    # Verify final status
    assert result.status == "AWAITING_APPROVAL"

    # Verify agent outputs were saved
    assert result.triage_result is not None
    assert result.investigation_result is not None

    # Agent 3 must not have executed
    assert result.resolution_result is None


# ==========================================
# TEST 2: APPROVAL ALLOWS AGENT 3
# ==========================================

@pytest.mark.asyncio
async def test_approved_workflow_runs_agent_three(
    db,
    ticket,
    monkeypatch
):

    # Prepare ticket at approval checkpoint
    ticket.status = "AWAITING_APPROVAL"

    ticket.investigation_result = (
        mock_investigation_result().model_dump_json()
    )

    db.commit()

    execution_order = []

    # Mock Agent 3
    async def fake_resolution(
        title,
        description,
        investigation_result
    ):

        execution_order.append("resolution")

        assert isinstance(
            investigation_result,
            InvestigationResult
        )

        return mock_resolution_result()

    monkeypatch.setattr(
        workflow,
        "run_resolution",
        fake_resolution
    )

    # Resume workflow
    result = await workflow.run_final_resolution(
        ticket,
        db
    )

    assert execution_order == ["resolution"]

    assert result.status == "COMPLETED"

    assert result.resolution_result is not None


# ==========================================
# TEST 3: AGENT 3 CANNOT RUN WITHOUT APPROVAL
# ==========================================

@pytest.mark.asyncio
async def test_agent_three_blocked_without_approval(
    db,
    ticket,
    monkeypatch
):

    # Ticket has not been approved
    ticket.status = "INVESTIGATING"

    db.commit()

    agent_three_called = False

    async def fake_resolution(*args):

        nonlocal agent_three_called

        agent_three_called = True

        return mock_resolution_result()

    monkeypatch.setattr(
        workflow,
        "run_resolution",
        fake_resolution
    )

    # Expect workflow to reject execution
    with pytest.raises(ValueError):

        await workflow.run_final_resolution(
            ticket,
            db
        )

    assert agent_three_called is False

    assert ticket.status == "INVESTIGATING"


# ==========================================
# TEST 4: REJECTED TICKET CANNOT RUN AGENT 3
# ==========================================

@pytest.mark.asyncio
async def test_rejected_ticket_cannot_run_agent_three(
    db,
    ticket,
    monkeypatch
):

    ticket.status = "REJECTED"

    ticket.investigation_result = (
        mock_investigation_result().model_dump_json()
    )

    db.commit()

    agent_three_called = False

    async def fake_resolution(*args):

        nonlocal agent_three_called

        agent_three_called = True

        return mock_resolution_result()

    monkeypatch.setattr(
        workflow,
        "run_resolution",
        fake_resolution
    )

    with pytest.raises(ValueError):

        await workflow.run_final_resolution(
            ticket,
            db
        )

    assert agent_three_called is False

    assert ticket.status == "REJECTED"
