import os, secrets, subprocess
from pathlib import Path
from mcp.server.fastmcp import FastMCP

ROOT = Path("app").resolve()
ROOT.mkdir(exist_ok=True)
KEY = secrets.token_urlsafe(24)
mcp = FastMCP("app-editor", host="0.0.0.0",
              streamable_http_path=f"/{KEY}/mcp")

def safe(path: str) -> Path:
    p = (ROOT / path).resolve()
    if not p.is_relative_to(ROOT):
        raise ValueError("Bawal lumabas sa app folder")
    return p

@mcp.tool()
def list_files() -> list[str]:
    """List all files in the app."""
    return [str(p.relative_to(ROOT)) for p in ROOT.rglob("*")
            if p.is_file() and "node_modules" not in p.parts]

@mcp.tool()
def read_file(path: str) -> str:
    """Read a text file."""
    return safe(path).read_text()

@mcp.tool()
def write_file(path: str, content: str) -> str:
    """Create or overwrite a file."""
    p = safe(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
    return "Saved"

@mcp.tool()
def run_command(command: str) -> str:
    """Run a shell command in the app folder to test it."""
    r = subprocess.run(command, shell=True, cwd=ROOT,
        capture_output=True, text=True, timeout=60,
        env={"PATH": os.environ["PATH"], "HOME": "/tmp"})
    return f"exit {r.returncode}\n{r.stdout}{r.stderr}"[-8000:]

print(f"https://{os.environ['CODESPACE_NAME']}-8000.app.github.dev/{KEY}/mcp")
Path("url.txt").write_text(f"https://{os.environ['CODESPACE_NAME']}-8000.app.github.dev/{KEY}/mcp")
mcp.run(transport="streamable-http")
