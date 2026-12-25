from pathlib import Path
import secrets
from urllib.parse import urlsplit

from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.notes import attach_notes, delete_note, save_note
from backend.packages import scan_npm_packages, scan_pip_packages
from backend import installer
from backend import projects
from backend.scanner import scan_languages


SESSION_TOKEN = secrets.token_urlsafe(32)


class PackageKey(BaseModel):
    manager: str = Field(min_length=1)
    environment: str = Field(min_length=1)
    name: str = Field(min_length=1)


class NoteRequest(PackageKey):
    note: str = Field(max_length=500)


class ProjectRequest(BaseModel):
    path: str = Field(min_length=1)


class CheckRequest(BaseModel):
    name: str = Field(min_length=1, max_length=214)
    environment: str | None = None


def _require_local_request(request: Request) -> None:
    host = request.headers.get("host", "")
    try:
        host_name = urlsplit(f"//{host}").hostname
    except ValueError:
        host_name = None
    origin = request.headers.get("origin")
    origin_name = None
    if origin is not None:
        try:
            origin_name = urlsplit(origin).hostname
        except ValueError:
            origin_name = None
    allowed = {"localhost", "127.0.0.1"}
    if host_name not in allowed or (origin is not None and origin_name not in allowed):
        raise HTTPException(status_code=403, detail="Localhost requests only")


def _require_session(request: Request, token: str | None) -> None:
    _require_local_request(request)
    if token is None or not secrets.compare_digest(token, SESSION_TOKEN):
        raise HTTPException(status_code=403, detail="Invalid or missing session token")


def _current_packages() -> list[dict]:
    results = []
    for scanner in (scan_pip_packages, scan_npm_packages):
        try:
            results.extend(scanner())
        except Exception:
            continue
    return results

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST = ROOT / "frontend" / "dist"

app = FastAPI(title="DevShelf", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-DevShelf-Token"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/languages")
def languages() -> dict[str, list[dict[str, str | None]]]:
    return {"languages": scan_languages()}


@app.get("/api/environments")
def environments() -> dict[str, list[str]]:
    return {"environments": installer.list_environments()}


@app.get("/api/session")
def session(request: Request) -> dict[str, str]:
    _require_local_request(request)
    return {"token": SESSION_TOKEN}


@app.post("/api/check")
def check_package(
    body: CheckRequest,
    request: Request,
    token: str | None = Header(default=None, alias="X-DevShelf-Token"),
) -> dict:
    _require_session(request, token)
    try:
        return installer.check_package(body.name, body.environment)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/packages")
def packages() -> dict[str, list]:
    results = []
    errors = []
    for manager, scanner in (("pip", scan_pip_packages), ("npm", scan_npm_packages)):
        try:
            results.extend(scanner())
        except Exception as error:
            errors.append({"manager": manager, "error": str(error)})
    import_mapping = dict(projects.package_import_mapping())
    for package in results:
        for import_name in package.get("_import_names", []):
            distributions = import_mapping.setdefault(import_name, [])
            if package.get("name") and package["name"] not in distributions:
                distributions.append(package["name"])
    try:
        project_scans = projects.scan_projects(import_mapping)
    except Exception as error:
        project_scans = []
        errors.append({"manager": "projects", "error": str(error)})
    projects.attach_project_usage(results, project_scans)
    enriched = attach_notes(results)
    for package in enriched:
        package.pop("_listed_in", None)
        package.pop("_import_names", None)
    response = {"packages": enriched, "errors": errors}
    project_warnings = [
        {"project": scan["name"], "warning": warning}
        for scan in project_scans for warning in scan["warnings"]
    ]
    if project_warnings:
        response["project_warnings"] = project_warnings
    return response


@app.get("/api/projects")
def list_projects() -> dict[str, list[dict]]:
    import_mapping: dict[str, list[str]] = {}
    warnings_by_project: dict[str, list[str]] = {}
    try:
        global_packages = scan_pip_packages()
    except Exception as error:
        global_packages = []
        for project in projects.get_projects():
            warnings_by_project[project["path"]] = [f"Unable to scan global pip packages: {error}"]
    for package in global_packages:
        if package.get("manager") != "pip" or package.get("environment") != "global":
            continue
        for import_name in package.get("_import_names", []):
            distributions = import_mapping.setdefault(import_name, [])
            if package.get("name") and package["name"] not in distributions:
                distributions.append(package["name"])
    scans = projects.scan_projects(import_mapping)
    return {
        "projects": [
            {
                "name": scan["name"],
                "path": scan["path"],
                "python_files_read": scan["python_files_read"],
                "warnings": warnings_by_project.get(scan["path"], []) + scan["warnings"],
                "missing_imports": scan["missing_imports"],
            }
            for scan in scans
        ]
    }


@app.post("/api/projects")
def create_project(
    body: ProjectRequest,
    request: Request,
    token: str | None = Header(default=None, alias="X-DevShelf-Token"),
) -> dict[str, dict[str, str]]:
    _require_session(request, token)
    try:
        project = projects.add_project(body.path)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"project": project}


@app.delete("/api/projects")
def remove_project(
    body: ProjectRequest,
    request: Request,
    token: str | None = Header(default=None, alias="X-DevShelf-Token"),
) -> dict[str, bool]:
    _require_session(request, token)
    return {"deleted": projects.delete_project(body.path)}


@app.put("/api/notes")
def put_note(
    body: NoteRequest,
    request: Request,
    token: str | None = Header(default=None, alias="X-DevShelf-Token"),
) -> dict[str, str]:
    _require_session(request, token)
    current = _current_packages()
    if not any(
        item.get("manager") == body.manager
        and item.get("environment") == body.environment
        and item.get("name") == body.name
        for item in current
    ):
        raise HTTPException(status_code=404, detail="Package is not in the current scan")
    try:
        save_note(body.manager, body.environment, body.name, body.note)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"note": body.note}


@app.delete("/api/notes")
def remove_note(
    body: PackageKey,
    request: Request,
    token: str | None = Header(default=None, alias="X-DevShelf-Token"),
) -> dict[str, bool]:
    _require_session(request, token)
    current = _current_packages()
    if not any(
        item.get("manager") == body.manager
        and item.get("environment") == body.environment
        and item.get("name") == body.name
        for item in current
    ):
        raise HTTPException(status_code=404, detail="Package is not in the current scan")
    return {"deleted": delete_note(body.manager, body.environment, body.name)}


if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{path:path}")
def frontend(path: str):
    requested = FRONTEND_DIST / path
    if path and requested.is_file() and FRONTEND_DIST in requested.resolve().parents:
        return FileResponse(requested)
    index = FRONTEND_DIST / "index.html"
    if index.is_file():
        return FileResponse(index)
    return {"message": "DevShelf frontend is not built yet. Run npm run build in frontend."}
