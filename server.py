"""
Chronodrive MCP server — exposes cart management as Claude tools.
"""
import asyncio

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from operations import run_operation

app = Server("chronodrive")


# ── Tool definitions ───────────────────────────────────────────────────────────

@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="search",
            description=(
                "Recherche des produits Chronodrive par mot-clé libre. "
                "Retourne les résultats classés par Chronodrive avec nom, marque, taille, prix et flags."
            ),
            inputSchema={
                "type": "object",
                "required": ["query"],
                "properties": {
                    "query": {"type": "string",  "description": "Terme de recherche libre, ex: 'tomates cerises', 'lait demi-écrémé'"},
                    "top_n": {"type": "integer", "description": "Nombre de résultats à retourner (défaut: 5)"},
                },
            },
        ),
        Tool(
            name="add_to_cart",
            description=(
                "Ajoute un produit au panier Chronodrive. "
                "Utiliser le productId retourné par 'search'."
            ),
            inputSchema={
                "type": "object",
                "required": ["product_id", "quantity"],
                "properties": {
                    "product_id": {"type": "string",  "description": "ID du produit (champ productId retourné par search)"},
                    "quantity":   {"type": "integer", "description": "Nombre d'unités à ajouter"},
                },
            },
        ),
        Tool(
            name="remove_from_cart",
            description="Supprime un produit spécifique du panier Chronodrive.",
            inputSchema={
                "type": "object",
                "required": ["product_id"],
                "properties": {
                    "product_id": {"type": "string", "description": "ID du produit à supprimer (champ productId retourné par search)"},
                },
            },
        ),
        Tool(
            name="reset_cart",
            description="Vide entièrement le panier Chronodrive.",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="get_cart",
            description="Retourne le contenu actuel du panier Chronodrive (produits, quantités, prix).",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="auth",
            description="Force le renouvellement du token d'authentification Chronodrive.",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


# ── Tool implementations ───────────────────────────────────────────────────────

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    try:
        result, _ = await asyncio.to_thread(run_operation, name, arguments)
    except Exception as e:
        result = f"Erreur: {e}"
    return [TextContent(type="text", text=result)]


# ── Entry point ────────────────────────────────────────────────────────────────

async def serve():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())

def main():
    asyncio.run(serve())


if __name__ == "__main__":
    main()
