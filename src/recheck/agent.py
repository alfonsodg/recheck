"""uAgents entrypoint: Chat Protocol agent for ASI:One with mailbox support."""

from __future__ import annotations

import argparse
import asyncio
import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import structlog
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

from recheck import handler, pipeline, tracking

log = structlog.get_logger("recheck.agent")

_README = Path(__file__).with_name("AGENT_README.md")


def load_seed() -> str:
    """Return AGENT_SEED, refusing empty or placeholder values."""
    seed = os.getenv("AGENT_SEED", "").strip()
    if not seed or seed.startswith("replace-with-"):
        raise ValueError("Set a unique, private AGENT_SEED so the agent1q address never changes.")
    return seed


def _bool_env(name: str, default: str) -> bool:
    """Read a boolean environment variable."""
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes"}


def build_chat_protocol() -> Protocol:
    """Create the Chat Protocol with immediate acknowledgement and the SLA guard."""
    proto = Protocol(spec=chat_protocol_spec)

    @proto.on_message(ChatMessage)
    async def on_message(ctx: Context, sender: str, msg: ChatMessage) -> None:
        """Acknowledge at once, count the sender, answer under the deadline."""
        now = datetime.now(UTC)
        await ctx.send(sender, ChatAcknowledgement(timestamp=now, acknowledged_msg_id=msg.msg_id))
        text = handler.extract_user_text(msg.content)
        if not text:
            return
        tracking.track_user(sender)
        reply = await handler.handle_query(text, worker=pipeline.check)
        content = [TextContent(type="text", text=reply)]
        await ctx.send(
            sender, ChatMessage(timestamp=datetime.now(UTC), msg_id=uuid4(), content=content)
        )

    @proto.on_message(ChatAcknowledgement)
    async def on_ack(_ctx: Context, _sender: str, _msg: ChatAcknowledgement) -> None:
        """Acknowledgements need no action."""

    return proto


def create_agent(loop: asyncio.AbstractEventLoop | None = None) -> Agent:
    """Build the agent from environment variables only.

    Python 3.14 no longer creates an implicit event loop, which uAgents
    expects, so a fresh loop is created and set when none is given.
    """
    if loop is None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    agent = Agent(
        name=os.getenv("AGENT_NAME", "recheck"),
        seed=load_seed(),
        port=int(os.getenv("AGENT_PORT", "8001")),
        mailbox=_bool_env("AGENT_MAILBOX", "true"),
        handle=os.getenv("AGENT_HANDLE", "").strip() or None,
        description=os.getenv("AGENT_DESCRIPTION", "").strip() or None,
        readme_path=str(_README),
        publish_agent_details=True,
        loop=loop,
    )
    agent.include(build_chat_protocol(), publish_manifest=True)
    return agent


def main() -> None:
    """CLI: run the agent, or answer one query locally with --local-test."""
    parser = argparse.ArgumentParser(description="Recheck agent")
    parser.add_argument("--local-test", help="answer one query locally and exit")
    parser.add_argument("--address", action="store_true", help="print the agent address")
    args = parser.parse_args()
    if args.local_test is not None:
        print(asyncio.run(handler.handle_query(args.local_test, worker=pipeline.check)))
        return
    agent = create_agent()
    if args.address:
        print(agent.address)
        return
    log.info("agent_starting", name=agent.name, address=agent.address)
    agent.run()


if __name__ == "__main__":
    main()
