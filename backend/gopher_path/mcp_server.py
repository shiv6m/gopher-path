"""MCP server: lets Claude, ChatGPT, Cursor etc. ask about UMN courses.

Run locally (stdio):   python -m gopher_path.mcp_server
Add to Claude Desktop: see README "Use it from Claude".
"""

from mcp.server.mcpserver import MCPServer  # MCP Python SDK v2

from . import tools

mcp = MCPServer(
    "gopher-path",
    instructions="Answers questions about University of Minnesota Twin Cities courses. "
    "Always cite the catalog_url and show raw prereq text; tell students to confirm with their advisor.",
)


@mcp.tool()
def search_courses(query: str, subject: str | None = None, lib_ed: str | None = None, limit: int = 10) -> list[dict]:
    """Search UMN Twin Cities courses by keyword or topic. Optionally filter by subject
    (e.g. "CSCI") or Liberal Education requirement (e.g. "Arts/Humanities")."""
    return tools.search_courses(query, subject=subject, lib_ed=lib_ed, limit=limit)


@mcp.tool()
def get_course(code: str) -> dict | None:
    """Full details for one course, e.g. "CSCI 4041": credits, description,
    lib ed, typically offered terms, prereq text and catalog link."""
    return tools.get_course(code)


@mcp.tool()
def get_prereqs(code: str) -> dict:
    """Prerequisites for a course as groups: every group must be satisfied by
    taking at least one course in it. Always show the raw catalog text too."""
    return tools.get_prereqs(code)


@mcp.tool()
def similar_courses(code: str, limit: int = 10) -> list[dict]:
    """Courses with the most similar content to the given one, e.g. to find
    an alternative when a course is full or not offered this term."""
    return tools.similar_courses(code, limit=limit)


@mcp.tool()
def course_unlocks(code: str) -> list[dict]:
    """Courses that list this course as a prerequisite."""
    return tools.unlocks(code)


@mcp.tool()
def check_plan(semesters: list[list[str]], completed: list[str] | None = None) -> dict:
    """Check a semester-by-semester plan for prerequisite problems.
    semesters is a list of terms, each a list of course codes."""
    return tools.check_plan(semesters, completed)


if __name__ == "__main__":
    mcp.run()
