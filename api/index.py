import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode

# Ensure root repository directory is on sys.path for Vercel Python runtime
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.main import app as fastapi_app


async def app(scope, receive, send):
    """ASGI entrypoint for Vercel Serverless Functions with query & header path rewriting."""
    if scope.get("type") == "http":
        raw_path = scope.get("path", "")
        qs = scope.get("query_string", b"").decode("utf-8")
        parsed_qs = parse_qs(qs, keep_blank_values=True)
        headers = {k.decode("utf-8"): v.decode("utf-8") for k, v in scope.get("headers", [])}

        if "debug_scope" in raw_path or "debug_scope" in qs:
            body = json.dumps({
                "scope_path": raw_path,
                "scope_qs": qs,
                "parsed_qs": parsed_qs,
                "headers": headers,
                "method": scope.get("method"),
            }).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("utf-8")),
                ],
            })
            await send({"type": "http.response.body", "body": body, "more_body": False})
            return

        target_path = None
        # 1. Check if Vercel passed path via query parameter from rewrite (:path* or (.*))
        if "path" in parsed_qs and parsed_qs["path"]:
            sub = parsed_qs["path"][0].lstrip("/")
            target_path = f"/api/{sub}"
            del parsed_qs["path"]
            scope["query_string"] = urlencode(parsed_qs, doseq=True).encode("utf-8")
        elif "0" in parsed_qs and parsed_qs["0"]:
            sub = parsed_qs["0"][0].lstrip("/")
            target_path = f"/api/{sub}"
            del parsed_qs["0"]
            scope["query_string"] = urlencode(parsed_qs, doseq=True).encode("utf-8")
        elif raw_path in ("/api/index.py", "/api", "/api/"):
            target_path = "/api/health"

        # 2. Check x-matched-path header if target_path still unresolved
        if not target_path or target_path in ("/api/index.py", "/api", "/api/"):
            for h_name, h_val in scope.get("headers", []):
                if h_name.lower() == b"x-matched-path":
                    val = h_val.decode("utf-8")
                    if val.startswith("/api/") and val not in ("/api/index.py", "/api", "/api/"):
                        target_path = val
                    break

        if target_path:
            scope["path"] = target_path

    await fastapi_app(scope, receive, send)


__all__ = ["app"]
