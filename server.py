from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-3-5-sonnet-20241022"
DEFAULT_ANTHROPIC_VERSION = "2023-06-01"

app = Flask(__name__)


def _add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, x-api-key, anthropic-version"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


@app.after_request
def after_request(response):
    return _add_cors_headers(response)


@app.route("/", methods=["GET"])
def index():
    return send_from_directory(BASE_DIR, "legal-assistance.html")


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/api/chat", methods=["POST", "OPTIONS"])
def chat():
    if request.method == "OPTIONS":
        return ("", 204)

    data = request.get_json(silent=True) or {}
    messages = data.get("messages")
    if not isinstance(messages, list) or not messages:
        return jsonify({"error": {"message": "'messages' must be a non-empty list."}}), 400

    api_key = request.headers.get("x-api-key") or os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return jsonify({"error": {"message": "Missing API key. Set x-api-key header or ANTHROPIC_API_KEY."}}), 400

    model = data.get("model") or DEFAULT_MODEL
    max_tokens = data.get("max_tokens", 1000)
    system = data.get("system", "")
    anthropic_version = request.headers.get("anthropic-version", DEFAULT_ANTHROPIC_VERSION)

    upstream_payload = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": messages,
    }
    if system:
        upstream_payload["system"] = system

    req = urllib.request.Request(
        ANTHROPIC_URL,
        data=json.dumps(upstream_payload).encode("utf-8"),
        headers={
            "content-type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": anthropic_version,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            body = resp.read().decode("utf-8")
        parsed = json.loads(body)
        return jsonify(parsed)
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            parsed_error = json.loads(raw)
            message = parsed_error.get("error", {}).get("message", raw)
        except json.JSONDecodeError:
            message = raw or f"Upstream HTTP {err.code}"
        return jsonify({"error": {"message": message}}), err.code
    except urllib.error.URLError as err:
        return jsonify({"error": {"message": f"Network error: {err.reason}"}}), 502
    except Exception as err:  # pragma: no cover
        return jsonify({"error": {"message": f"Unexpected server error: {err}"}}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=True)
