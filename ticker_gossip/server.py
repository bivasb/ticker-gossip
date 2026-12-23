"""Expose a compiled LangGraph through the official A2A Python SDK."""

import argparse
import json
import logging

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.apps import A2AStarletteApplication
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
    DataPart,
    InvalidParamsError,
    Part,
    TaskState,
    UnsupportedOperationError,
)
from a2a.utils import new_agent_text_message, new_task
from a2a.utils.errors import ServerError
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .config import Settings
from .graphs import build_news_graph, build_watchlist_graph
from .schemas import BriefRequest

logger = logging.getLogger(__name__)


def read_request(context: RequestContext) -> BriefRequest:
    if context.message is None:
        raise ValueError("A message is required.")
    data_parts = [part.root.data for part in context.message.parts
                  if isinstance(part.root, DataPart)]
    if len(data_parts) == 1:
        return BriefRequest.model_validate(data_parts[0])
    if not data_parts:
        # JSON text also works when experimenting with an A2A inspector.
        return BriefRequest.model_validate_json(context.get_user_input())
    raise ValueError("Send exactly one request data part.")


class GraphExecutor(AgentExecutor):
    def __init__(self, graph, name):
        self.graph, self.name = graph, name

    async def execute(self, context: RequestContext, event_queue: EventQueue):
        try:
            request = read_request(context)
        except (ValueError, ValidationError):
            raise ServerError(error=InvalidParamsError(
                message="Expected tickers (1-5), mode (demo/live), days (1-7), and headline limit (1-3)."
            )) from None
        # One message creates one brief. Task resumption is outside this version's scope.
        if context.current_task:
            raise ServerError(error=UnsupportedOperationError(message="Create a new brief task."))
        task = new_task(context.message)
        await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)
        await updater.update_status(TaskState.working, new_agent_text_message(
            f"{self.name}: starting {request.mode} workflow", task.context_id, task.id
        ))
        result = None
        try:
            async for mode, value in self.graph.astream(
                {"request": request.model_dump()}, stream_mode=["updates", "custom"]
            ):
                if mode == "custom":
                    description = f"{value['agent']}: {value['message']}"
                else:
                    step, update = next(iter(value.items()))
                    description = f"{self.name}: completed {step}"
                    if "result" in update:
                        result = update["result"]
                await updater.update_status(TaskState.working, new_agent_text_message(
                    description, task.context_id, task.id
                ))
            if result is None:
                raise ValueError("Workflow ended without a result.")
            await updater.add_artifact(
                [Part(root=DataPart(data=result))], name=f"{self.name.lower()}-result.json"
            )
            await updater.complete()
        except Exception as exc:
            # Log the type only. Provider exceptions can contain authenticated request URLs.
            logger.error("%s task failed (%s)", self.name, type(exc).__name__)
            message = (str(exc) if isinstance(exc, ValueError) else
                       "Workflow failed. Check agent reachability and local configuration.")
            await updater.update_status(TaskState.failed, new_agent_text_message(
                message[:500], task.context_id, task.id
            ), final=True)

    async def cancel(self, context: RequestContext, event_queue: EventQueue):
        raise ServerError(error=UnsupportedOperationError(
            message="Cancellation is not implemented for these short tasks."
        ))


def create_app(agent: str, settings: Settings | None = None, public_url: str | None = None):
    settings = settings or Settings.load()
    is_news = agent == "news"
    name = "News Analyst" if is_news else "Watchlist"
    skill = AgentSkill(
        id="classify_company_news" if is_news else "watchlist_brief",
        name=name,
        description="Classify supplied ticker news" if is_news else "Produce a sourced watchlist brief",
        tags=["finance", "news", "langgraph"],
        examples=[json.dumps({"tickers": ["NVDA", "AMD", "MSFT"], "mode": "demo"})],
    )
    card = AgentCard(
        name=name, description=f"Ticker Gossip {name}, powered by LangGraph",
        url=public_url or (settings.news_url if is_news else settings.watchlist_url),
        version="0.1.0", protocol_version="0.3.0",
        default_input_modes=["application/json"], default_output_modes=["application/json"],
        capabilities=AgentCapabilities(streaming=True, push_notifications=False), skills=[skill],
    )
    graph = build_news_graph(settings) if is_news else build_watchlist_graph(settings)
    handler = DefaultRequestHandler(
        agent_executor=GraphExecutor(graph, name), task_store=InMemoryTaskStore()
    )
    app = A2AStarletteApplication(agent_card=card, http_handler=handler).build()

    async def ping(request: Request):
        return JSONResponse({"status": "Healthy"})

    app.routes.append(Route("/ping", ping, methods=["GET"]))
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", choices=["news", "watchlist"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int)
    parser.add_argument("--public-url")
    args = parser.parse_args()
    port = args.port or (9001 if args.agent == "news" else 9000)
    uvicorn.run(create_app(args.agent, public_url=args.public_url), host=args.host, port=port,
                log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
