import hashlib
import hmac
import json
import logging
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import azure.functions as func
from azure.cosmos import CosmosClient
from azure.cosmos.exceptions import (
    CosmosBatchOperationError,
    CosmosHttpResponseError,
    CosmosResourceNotFoundError,
)

API_PACKAGE_VERSION = "python-managed-functions-v1"
ALLOWED_REACTIONS = {"thumbsUp", "heart"}
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_REQUEST_BYTES = 2048
MAX_ACTIONS_PER_IP_PER_STORY_PER_DAY = 40
_container = None


def get_container():
    global _container
    if _container is None:
        connection_string = os.environ["COSMOS_CONNECTION_STRING"]
        database_name = os.environ["COSMOS_DATABASE"]
        container_name = os.environ["COSMOS_CONTAINER"]
        _container = (
            CosmosClient.from_connection_string(connection_string)
            .get_database_client(database_name)
            .get_container_client(container_name)
        )
    return _container


def allowed_story_slugs() -> set[str]:
    path = Path(__file__).with_name("story-slugs.json")
    return set(json.loads(path.read_text(encoding="utf-8")))


def validate_client_id(value: str) -> str:
    parsed = UUID(value)
    if parsed.version != 4 or str(parsed) != value.lower():
        raise ValueError("Reader identifier must be a canonical UUIDv4.")
    return str(parsed)


def response(payload: dict, status_code: int = 200) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps(payload),
        status_code=status_code,
        mimetype="application/json",
        headers={
            "Cache-Control": "no-store",
            "X-Dilan-Api": API_PACKAGE_VERSION,
        },
    )


def validate_same_origin(req: func.HttpRequest) -> bool:
    if req.headers.get("Sec-Fetch-Site", "").lower() == "same-origin":
        return True
    origin = req.headers.get("Origin")
    if not origin:
        return False
    host = (
        req.headers.get("X-Forwarded-Host")
        or req.headers.get("X-Original-Host")
        or req.headers.get("Host")
        or ""
    )
    host = host.split(",", 1)[0].strip()
    return origin.rstrip("/") in {f"https://{host}", f"http://{host}"}


def client_ip(req: func.HttpRequest) -> str:
    forwarded = req.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    return req.headers.get("X-Azure-ClientIP") or "unknown"


def rate_limit_id(address: str, story_slug: str) -> str:
    connection_string = os.environ["COSMOS_CONNECTION_STRING"]
    secret_match = re.search(r"(?:^|;)AccountKey=([^;]+)", connection_string, re.IGNORECASE)
    if not secret_match:
        raise KeyError("COSMOS_CONNECTION_STRING AccountKey")
    digest = hmac.new(
        secret_match.group(1).encode("utf-8"),
        address.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"rate-{story_slug}-{digest}-{datetime.now(UTC).date().isoformat()}"


def reserve_daily_action(container, story_slug: str, address: str) -> bool:
    item_id = rate_limit_id(address, story_slug)
    try:
        item = container.read_item(item=item_id, partition_key=story_slug)
    except CosmosResourceNotFoundError:
        item = {
            "id": item_id,
            "storySlug": story_slug,
            "kind": "rate-limit",
            "count": 1,
            "ttl": 172800,
        }
        try:
            container.create_item(item)
            return True
        except CosmosHttpResponseError as error:
            if error.status_code != 409:
                raise
            item = container.read_item(item=item_id, partition_key=story_slug)

    try:
        container.patch_item(
            item=item_id,
            partition_key=story_slug,
            patch_operations=[{"op": "incr", "path": "/count", "value": 1}],
            filter_predicate=(
                f"FROM c WHERE c.count < {MAX_ACTIONS_PER_IP_PER_STORY_PER_DAY}"
            ),
        )
        return True
    except CosmosHttpResponseError as error:
        if error.status_code in {412, 449}:
            return False
        raise


def read_counts(container, story_slug: str) -> dict:
    try:
        item = container.read_item(item=story_slug, partition_key=story_slug)
    except CosmosResourceNotFoundError:
        item = {
            "id": story_slug,
            "storySlug": story_slug,
            "kind": "counts",
            "thumbsUp": 0,
            "heart": 0,
            "reads": 0,
        }
        try:
            item = container.create_item(item)
        except CosmosHttpResponseError as error:
            if error.status_code != 409:
                raise
            item = container.read_item(item=story_slug, partition_key=story_slug)
    return item


def selected_reactions(container, story_slug: str, client_id: str) -> dict[str, bool]:
    if not client_id:
        return {"thumbsUp": False, "heart": False}
    vote_id = hashlib.sha256(client_id.encode("utf-8")).hexdigest()
    try:
        vote = container.read_item(item=vote_id, partition_key=story_slug)
    except CosmosResourceNotFoundError:
        return {"thumbsUp": False, "heart": False}
    return {
        "thumbsUp": bool(vote.get("thumbsUp", False)),
        "heart": bool(vote.get("heart", False)),
    }


def result_payload(counts: dict, selected: dict[str, bool]) -> dict:
    return {
        "counts": {
            "thumbsUp": max(0, int(counts.get("thumbsUp", 0))),
            "heart": max(0, int(counts.get("heart", 0))),
            "reads": max(0, int(counts.get("reads", 0))),
        },
        "selected": selected,
    }


def record_reaction(
    container,
    story_slug: str,
    reaction: str,
    client_id: str,
    address: str = "unknown",
) -> dict:
    vote_id = hashlib.sha256(client_id.encode("utf-8")).hexdigest()
    vote_exists = True
    try:
        vote = container.read_item(item=vote_id, partition_key=story_slug)
    except CosmosResourceNotFoundError:
        vote_exists = False
        vote = {
            "id": vote_id,
            "storySlug": story_slug,
            "kind": "vote",
            "thumbsUp": False,
            "heart": False,
        }

    selected = {
        "thumbsUp": bool(vote.get("thumbsUp", False)),
        "heart": bool(vote.get("heart", False)),
    }
    counts = read_counts(container, story_slug)
    if selected[reaction]:
        return result_payload(counts, selected)
    if not reserve_daily_action(container, story_slug, address):
        raise PermissionError("Daily reaction limit reached.")

    vote[reaction] = True
    try:
        vote_operation = (
            (
                "replace",
                (vote_id, vote),
                {"if_match_etag": vote["_etag"]},
            )
            if vote_exists
            else ("create", (vote,), {})
        )
        container.execute_item_batch(
            [
                vote_operation,
                (
                    "patch",
                    (story_slug, [{"op": "incr", "path": f"/{reaction}", "value": 1}]),
                    {},
                ),
            ],
            partition_key=story_slug,
        )
    except CosmosBatchOperationError as error:
        if error.status_code not in {409, 412}:
            logging.exception("Failed to record %s for story %s", reaction, story_slug)
            raise
        counts = read_counts(container, story_slug)
        current = selected_reactions(container, story_slug, client_id)
        if current[reaction]:
            return result_payload(counts, current)
        raise
    selected[reaction] = True
    return result_payload(read_counts(container, story_slug), selected)


def record_read(
    container,
    story_slug: str,
    client_id: str,
    address: str = "unknown",
) -> dict:
    today = datetime.now(UTC).date().isoformat()
    vote_id = hashlib.sha256(client_id.encode("utf-8")).hexdigest()
    vote_exists = True
    try:
        vote = container.read_item(item=vote_id, partition_key=story_slug)
    except CosmosResourceNotFoundError:
        vote_exists = False
        vote = {
            "id": vote_id,
            "storySlug": story_slug,
            "kind": "vote",
            "thumbsUp": False,
            "heart": False,
        }

    selected = {
        "thumbsUp": bool(vote.get("thumbsUp", False)),
        "heart": bool(vote.get("heart", False)),
    }
    counts = read_counts(container, story_slug)
    if vote.get("lastReadDate") == today:
        return result_payload(counts, selected)
    if not reserve_daily_action(container, story_slug, address):
        raise PermissionError("Daily read limit reached.")

    vote["lastReadDate"] = today
    vote_operation = (
        ("replace", (vote_id, vote), {"if_match_etag": vote["_etag"]})
        if vote_exists
        else ("create", (vote,), {})
    )
    container.execute_item_batch(
        [
            vote_operation,
            (
                "patch",
                (story_slug, [{"op": "incr", "path": "/reads", "value": 1}]),
                {},
            ),
        ],
        partition_key=story_slug,
    )
    return result_payload(read_counts(container, story_slug), selected)


def handle_reactions(req: func.HttpRequest) -> func.HttpResponse:
    story_slug = req.route_params.get("story_slug", "")
    if not SLUG_PATTERN.fullmatch(story_slug) or story_slug not in allowed_story_slugs():
        return response({"error": "Unknown story."}, 404)

    try:
        client_id = validate_client_id(req.headers.get("X-Reaction-Client", ""))
    except (AttributeError, TypeError, ValueError):
        if req.method == "POST":
            return response({"error": "A valid anonymous reader identifier is required."}, 400)
        client_id = ""

    if req.method == "POST" and not validate_same_origin(req):
        return response({"error": "Cross-origin reactions are not allowed."}, 403)

    try:
        container = get_container()
        counts = read_counts(container, story_slug)
        selected = selected_reactions(container, story_slug, client_id)
        if req.method == "GET":
            return response(result_payload(counts, selected))

        if len(req.get_body()) > MAX_REQUEST_BYTES:
            return response({"error": "Reaction request is too large."}, 413)
        try:
            body = req.get_json()
        except ValueError:
            return response({"error": "The request body must be valid JSON."}, 400)
        reaction = body.get("reaction") if isinstance(body, dict) else None
        if reaction not in ALLOWED_REACTIONS:
            return response({"error": "Reaction must be thumbsUp or heart."}, 400)
        return response(
            record_reaction(container, story_slug, reaction, client_id, client_ip(req))
        )
    except KeyError as error:
        logging.exception("Missing API configuration: %s", error)
        return response({"error": "Reaction storage is not configured."}, 503)
    except (CosmosBatchOperationError, CosmosHttpResponseError):
        return response({"error": "Reaction storage is temporarily unavailable."}, 503)
    except PermissionError:
        return response({"error": "Daily encouragement limit reached."}, 429)


def handle_read_story(req: func.HttpRequest) -> func.HttpResponse:
    story_slug = req.route_params.get("story_slug", "")
    if not SLUG_PATTERN.fullmatch(story_slug) or story_slug not in allowed_story_slugs():
        return response({"error": "Unknown story."}, 404)
    try:
        client_id = validate_client_id(req.headers.get("X-Reaction-Client", ""))
    except (AttributeError, TypeError, ValueError):
        return response({"error": "A valid anonymous reader identifier is required."}, 400)
    if not validate_same_origin(req):
        return response({"error": "Cross-origin read tracking is not allowed."}, 403)

    try:
        return response(
            record_read(get_container(), story_slug, client_id, client_ip(req))
        )
    except KeyError as error:
        logging.exception("Missing API configuration: %s", error)
        return response({"error": "Reaction storage is not configured."}, 503)
    except (CosmosBatchOperationError, CosmosHttpResponseError):
        logging.exception("Unable to record read for story %s", story_slug)
        return response({"error": "Read counting is temporarily unavailable."}, 503)
    except PermissionError:
        return response({"error": "Daily read limit reached."}, 429)

