from __future__ import annotations

import argparse
import asyncio
from typing import Any

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from mcp.server.fastmcp import FastMCP

from .instruction_builder import (
    DEFAULT_CAROUSEL_MAX_ITEMS,
    DEFAULT_MAX_DEPTH,
    DEFAULT_TABLE_MAX_COLUMNS,
    DEFAULT_TABLE_MIN_ITEMS,
    JsonValue,
    suggest_instructions,
)

mcp = FastMCP("low-code-ui-instruction-server")
app = FastAPI(title="low-code-ui-mcp", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class SuggestRequest(BaseModel):
    data: dict[str, Any]
    carousel_max_items: int = Field(default=DEFAULT_CAROUSEL_MAX_ITEMS, ge=1)
    table_min_items: int = Field(default=DEFAULT_TABLE_MIN_ITEMS, ge=1)
    table_max_columns: int = Field(default=DEFAULT_TABLE_MAX_COLUMNS, ge=1)
    max_depth: int = Field(default=DEFAULT_MAX_DEPTH, ge=0)


@mcp.tool()
def suggest_ui_instructions(
    data: dict[str, Any],
    carousel_max_items: int = DEFAULT_CAROUSEL_MAX_ITEMS,
    table_min_items: int = DEFAULT_TABLE_MIN_ITEMS,
    table_max_columns: int = DEFAULT_TABLE_MAX_COLUMNS,
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> dict[str, Any]:
    """Suggest @workspace/ui renderer instructions for a JSON-like object."""
    return suggest_instructions(
        data,
        carousel_max_items=carousel_max_items,
        table_min_items=table_min_items,
        table_max_columns=table_max_columns,
        max_depth=max_depth,
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/suggest-ui-instructions")
async def suggest_ui_instructions_http(payload: SuggestRequest) -> dict[str, Any]:
    return await asyncio.to_thread(
        suggest_instructions,
        payload.data,
        carousel_max_items=payload.carousel_max_items,
        table_min_items=payload.table_min_items,
        table_max_columns=payload.table_max_columns,
        max_depth=payload.max_depth,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Low-code UI MCP server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default="stdio",
        help="Server transport: stdio for MCP clients, http for REST endpoint",
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind host when using --transport http")
    parser.add_argument("--port", type=int, default=8000, help="HTTP bind port when using --transport http")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.transport == "http":
        uvicorn.run(app, host=args.host, port=args.port)
        return

    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()