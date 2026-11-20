import re
import html
import httpx
from mcp.server.fastmcp import FastMCP
from careerpilot.fixtures import fixture_jobs
from careerpilot.contracts import JobBatch, Job

mcp = FastMCP("CareerPilot Jobs")


@mcp.tool()
async def search_jobs(source: str, board: str = "") -> dict:
    """Read synthetic fixtures or a fixed-origin public Greenhouse board; never submit."""
    if source in ("board_a", "board_b"):
        return JobBatch(jobs=fixture_jobs(source)).model_dump()
    if source != "greenhouse" or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", board):
        raise ValueError("Unsupported source or invalid board name")
    async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
        board_response = await client.get(f"https://boards-api.greenhouse.io/v1/boards/{board}")
        board_response.raise_for_status()
        company = board_response.json().get("name") or board
        response = await client.get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", params={"content":"true"})
        response.raise_for_status()
        if len(response.content) > 5_000_000: raise ValueError("Source response too large")
        data = response.json()
    jobs = []
    for row in data.get("jobs", [])[:100]:
        # Do not hallucinate requirements: live unparsed fields remain unknown.
        jobs.append(Job(id=f"greenhouse:{board}:{row['id']}", title=row["title"], company=company,
                        location=row.get("location",{}).get("name","Unknown"), skills=[], min_experience=None,
                        description=html.unescape(re.sub("<[^>]+>", " ", row.get("content", "")))[:20000],
                        source="greenhouse", url=row["absolute_url"],
                        company_url=f"https://job-boards.greenhouse.io/{board}", synthetic=False))
    return JobBatch(jobs=jobs).model_dump()


@mcp.tool()
async def search_jobspy(search: dict) -> dict:
    """Discover public listings; unknown requirements remain unknown."""
    from careerpilot.discovery import SearchQuery
    from careerpilot.live_sources import search_live as search_connector
    return (await search_connector(SearchQuery.model_validate(search))).model_dump()


if __name__ == "__main__":
    mcp.run(transport="stdio")
