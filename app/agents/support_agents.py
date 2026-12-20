import os
from dotenv import load_dotenv

from pydantic import BaseModel, Field
from typing import Literal

from agents import Agent, Runner
from agents.decorators import tool


load_dotenv()

# Optional model override.
# If unset, the SDK uses its configured default.
MODEL = os.getenv("OPENAI_MODEL") or None


# -----------------------------
# AGENT OUTPUT MODELS
# -----------------------------

class TriageResult(BaseModel):
    category: str

    severity: Literal[
        "low",
        "medium",
        "high",
        "critical"
    ]

    summary: str
    key_details: list[str]


class InvestigationResult(BaseModel):
    likely_causes: list[str]

    recommended_solution: str

    evidence: list[str]

    confidence: float = Field(
        ge=0.0,
        le=1.0
    )


class ResolutionResult(BaseModel):
    customer_response: str

    internal_notes: str

    troubleshooting_steps: list[str]


# -----------------------------
# MOCK KNOWLEDGE BASE
# -----------------------------

KNOWLEDGE_BASE = [
    {
        "title": "Session cookie not persisted",
        "keywords": [
            "session",
            "cookie",
            "refresh",
            "logout",
            "authentication"
        ],
        "content": """
        If users are logged out after refreshing a page,
        inspect cookie persistence and expiration settings.

        Check whether the cookie has an appropriate Path,
        SameSite and Secure configuration.

        Also verify that the backend correctly validates
        the session on subsequent requests.
        """
    },
    {
        "title": "Expired authentication token",
        "keywords": [
            "token",
            "expired",
            "jwt",
            "authentication"
        ],
        "content": """
        Check token expiration and refresh-token handling.
        Verify that the frontend correctly refreshes
        expired access tokens.
        """
    }
]


# -----------------------------
# AGENT TOOL
# -----------------------------

@tool
def search_knowledge_base(query: str) -> str:
    """Search the support knowledge base for relevant known issues."""

    query_words = set(query.lower().split())

    results = []

    for article in KNOWLEDGE_BASE:

        keywords = set(article["keywords"])

        if query_words.intersection(keywords):
            results.append(article)

    if not results:
        return "No matching knowledge base articles found."

    return "\n\n".join(
        f"Title: {article['title']}\n"
        f"Content: {article['content']}"
        for article in results
    )



# -----------------------------
# AGENT 1: TRIAGE
# -----------------------------

triage_agent = Agent(
    name="Triage Agent",

    instructions="""
    You are a technical support ticket triage specialist.

    Your job is to analyze incoming support tickets.

    Determine:
    - The issue category.
    - The severity.
    - A concise summary.
    - Important technical details.

    Severity guidelines:

    LOW:
    Minor inconvenience with an available workaround.

    MEDIUM:
    Noticeable functionality problem affecting a user.

    HIGH:
    Major functionality is broken or the user cannot
    perform an important task.

    CRITICAL:
    Severe outage, major security incident, or widespread
    service disruption.

    Do not invent technical details.
    If something is unknown, say so in the summary.
    """,

    output_type=TriageResult,

    model=MODEL
)


# -----------------------------
# AGENT 2: INVESTIGATION
# -----------------------------

investigation_agent = Agent(
    name="Investigation Agent",

    instructions="""
    You are a technical support investigation specialist.

    You receive:
    1. The original support ticket.
    2. The triage agent's analysis.

    Your job is to investigate the issue.

    IMPORTANT:
    You MUST use the search_knowledge_base tool
    before producing your investigation.

    Use the search results as supporting evidence.

    Determine:
    - Likely causes.
    - A recommended solution.
    - Supporting evidence.
    - Your confidence in the recommendation.

    Do not claim that a cause is confirmed unless
    the available evidence actually confirms it.

    Do not execute any changes or claim that the
    problem has been fixed.

    Your output is a proposed solution for human review.
    """,

    tools=[search_knowledge_base],

    output_type=InvestigationResult,

    model=MODEL
)


# -----------------------------
# AGENT 3: RESOLUTION
# -----------------------------

resolution_agent = Agent(
    name="Resolution Agent",

    instructions="""
    You are a technical support resolution specialist.

    You receive the original ticket and an investigation
    report that has already been approved by a human.

    Your job is to prepare the final resolution.

    Produce:
    - A professional customer-facing response.
    - Internal notes describing the resolution.
    - Clear troubleshooting steps for the customer.

    Do not invent completed actions.

    IMPORTANT:
    You are preparing a resolution, not actually
    modifying the customer's application or infrastructure.

    Be clear about what the customer needs to do.
    """,

    output_type=ResolutionResult,

    model=MODEL
)



# -----------------------------
# AGENT EXECUTION FUNCTIONS
# -----------------------------

async def run_triage(title: str, description: str):

    prompt = f"""
    Ticket title: {title}

    Ticket description:
    {description}
    """

    result = await Runner.run(
        triage_agent,
        prompt
    )

    return result.final_output


async def run_investigation(
    title: str,
    description: str,
    triage_result: TriageResult
):

    prompt = f"""
    Original ticket:

    Title: {title}
    Description: {description}

    Triage analysis:
    {triage_result.model_dump_json(indent=2)}

    Investigate this issue and recommend a solution.
    """

    result = await Runner.run(
        investigation_agent,
        prompt
    )

    return result.final_output


async def run_resolution(
    title: str,
    description: str,
    investigation_result: InvestigationResult
):

    prompt = f"""
    Original ticket:

    Title: {title}
    Description: {description}

    Approved investigation:

    {investigation_result.model_dump_json(indent=2)}

    Prepare the final resolution.
    """

    result = await Runner.run(
        resolution_agent,
        prompt
    )

    return result.final_output
