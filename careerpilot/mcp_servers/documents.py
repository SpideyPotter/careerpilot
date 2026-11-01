import base64
import io
from mcp.server.fastmcp import FastMCP
from pypdf import PdfReader
from careerpilot.contracts import Profile

mcp = FastMCP("CareerPilot Documents")


@mcp.tool()
def validate_profile(profile: dict) -> dict:
    """Normalize explicitly user-verified facts; never infer qualifications."""
    return Profile.model_validate(profile).model_dump()


@mcp.tool()
def extract_pdf_text(content_base64: str) -> dict:
    """Extract text from a bounded PDF payload. Text remains untrusted and unverified."""
    if len(content_base64) > 2_800_000: raise ValueError("PDF exceeds 2 MiB limit")
    raw = base64.b64decode(content_base64, validate=True)
    if len(raw) > 2_097_152 or not raw.startswith(b"%PDF-"): raise ValueError("Expected PDF under 2 MiB")
    reader = PdfReader(io.BytesIO(raw))
    if reader.is_encrypted or len(reader.pages) > 20: raise ValueError("Use an unencrypted PDF of at most 20 pages")
    text = "\n".join((page.extract_text() or "") for page in reader.pages)[:30000]
    from careerpilot.resume_parser import prefill_resume
    return {"text":text, "pages":len(reader.pages), **prefill_resume(text)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
