"""Shared A2A client for browser -> Watchlist and Watchlist -> News Analyst."""

from uuid import uuid4

import httpx
from a2a.client import A2ACardResolver, A2AClient
from a2a.client.errors import A2AClientJSONRPCError
from a2a.types import (
    DataPart,
    Message,
    MessageSendParams,
    Part,
    Role,
    SendStreamingMessageRequest,
)


async def stream_task(url: str, payload: dict):
    """Discover the remote agent, then yield its protocol events as plain dicts.

    A2AClient is the SDK 0.3 compatibility client. The dependency is deliberately
    held below 0.4 so this tutorial's JSON-RPC transport stays reproducible.
    """
    async with httpx.AsyncClient(timeout=180, trust_env=False) as http:
        card = await A2ACardResolver(httpx_client=http, base_url=url).get_agent_card()
        yield {"kind": "discovery", "name": card.name, "url": url,
               "skills": [skill.id for skill in card.skills]}
        # Use the configured endpoint. Discovery must not redirect requests elsewhere.
        card = card.model_copy(update={"url": url})
        client = A2AClient(httpx_client=http, agent_card=card)
        request = SendStreamingMessageRequest(
            id=str(uuid4()),
            params=MessageSendParams(message=Message(
                role=Role.user, message_id=str(uuid4()),
                parts=[Part(root=DataPart(data=payload))],
            )),
        )
        try:
            async for response in client.send_message_streaming(request):
                root = response.root
                if hasattr(root, "error"):
                    raise ValueError(f"A2A request failed with code {root.error.code}.")
                yield root.result.model_dump(mode="json", by_alias=True, exclude_none=True)
        except A2AClientJSONRPCError:
            # SDK 0.3 can raise before yielding an error envelope. Keep the same
            # safe application error for both paths; never render raw SDK details.
            raise ValueError("A2A request failed: the remote endpoint rejected the message.") from None


def artifact_data(event: dict):
    if event.get("kind") == "artifact-update":
        for part in event.get("artifact", {}).get("parts", []):
            if part.get("kind") == "data":
                return part["data"]
    return None


def status_text(event: dict) -> str:
    if event.get("kind") == "discovery":
        return f"Discovered {event['name']} through its Agent Card"
    if event.get("kind") == "status-update":
        status = event.get("status", {})
        parts = status.get("message", {}).get("parts", [])
        text = " ".join(p.get("text", "") for p in parts if p.get("kind") == "text")
        return f"{status.get('state', '')}: {text}".strip(": ")
    if event.get("kind") == "artifact-update":
        return f"Received artifact: {event.get('artifact', {}).get('name', 'result')}"
    return ""


async def collect_task(url: str, payload: dict, on_event=None):
    result = None
    completed = False
    async for event in stream_task(url, payload):
        if on_event:
            on_event(event)
        data = artifact_data(event)
        if data is not None:
            result = data
        status = event.get("status", {}).get("state")
        if status in {"failed", "rejected", "canceled", "input-required"}:
            raise ValueError(status_text(event) or "Remote task did not complete.")
        if status == "completed":
            completed = True
    if result is None or not completed:
        raise ValueError("Remote agent did not return a completed task with a JSON artifact.")
    return result
