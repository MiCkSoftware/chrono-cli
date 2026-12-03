# chrono-cli

Fork de [chronodrive-mcp](https://github.com/y-vex/chronodrive-mcp) pour gérer un panier Chronodrive depuis le terminal. Le serveur MCP reste disponible.

## Installation

Python 3.11 ou supérieur et un compte Chronodrive sont requis.

```sh
git clone https://github.com/MiCkSoftware/chrono-cli.git
cd chrono-cli
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
```

Renseignez `CHRONODRIVE_EMAIL`, `CHRONODRIVE_PASSWORD` et `CHRONODRIVE_STORE_ID` dans `.env`. L'identifiant du magasin figure dans l'URL de Chronodrive (`/store/XXXX`). La CLI lit le fichier `.env` du répertoire courant. Depuis un autre dossier, utilisez `chrono-cli --env-file /chemin/vers/.env cart` ou exportez les variables d'environnement.

## Commandes

```sh
chrono-cli search "tomates cerises" --limit 5
chrono-cli cart
chrono-cli add ID_PRODUIT 2
chrono-cli remove ID_PRODUIT
chrono-cli clear --yes
chrono-cli auth
```

Utilisez le champ `productId` d'un résultat de recherche pour ajouter ou retirer un produit. La quantité par défaut est 1. Les recherches et les paniers contenant des articles sont affichés en JSON. Un code de sortie non nul signale une erreur.

## Serveur MCP

## Tools

| Tool | Description |
|---|---|
| `search` | Free-text product search. Returns top results ordered by Chronodrive's own ranking, with price and flags. |
| `add_to_cart` | Add a product to the cart by `productId` and quantity. |
| `remove_from_cart` | Remove a specific product from the cart by `productId`. |
| `get_cart` | Return current cart contents — products, quantities, and total. |
| `reset_cart` | Empty the entire cart. |
| `auth` | Force token renewal (called automatically on 401). |

### `search` response fields

Each result includes:

- `name`, `brand`, `size`, `productId`
- `price` — unit price
- `pricePerKg` — price per kg or litre
- `stock` — `HIGH_STOCK`, `LOW_STOCK`, etc.
- `remainingStock` — number of units available
- `flags` — `fresh`, `frozen`, `organic`, `french`

## Use case: meal-based grocery automation

The primary use case is letting your AI assistant turn a weekly meal plan into a filled cart automatically.

Give it your recipes (as a file, a list, or in conversation) and ask it to fill your Chronodrive cart. It will:

1. Extract each ingredient with its quantity and unit from the recipes
2. Call `search` for each one, picking the best raw product (fresh, in stock, right size)
3. Present the selection for your review — you can swap any item before it goes in
4. Call `add_to_cart` for each validated product

Example prompt:
```
Here are my 3 meals for the week: [pasta bolognese for 4, chicken stir-fry for 4, lentil soup for 4].
Consolidate the ingredients, search for each one on Chronodrive, and add them to my cart.
```


## Setup

**Requirements:** Python 3.11+, a Chronodrive account, your store ID.

```bash
git clone https://github.com/y-vex/chronodrive-mcp
cd chronodrive-mcp
python -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env   # fill in your credentials
```

Your store ID appears in the URL when you log in: `chronodrive.com/store/XXXX`.

## Client configuration

This server works with any MCP-compatible client: Claude Code, Claude Desktop, Cursor, Windsurf, Zed, ChatGPT, or any custom agent built with the MCP SDK.

Each client has its own way to register an MCP server. The common parameters are always:

- **command** — path to the Python interpreter in your venv
- **args** — path to `server.py`
- **env** — your three credentials (`CHRONODRIVE_EMAIL`, `CHRONODRIVE_PASSWORD`, `CHRONODRIVE_STORE_ID`)

**Claude Code** — create a `.mcp.json` file in your project directory (keep it out of git):

```json
{
  "mcpServers": {
    "chronodrive": {
      "command": "/absolute/path/to/chronodrive-mcp/.venv/bin/python",
      "args": ["/absolute/path/to/chronodrive-mcp/server.py"],
      "env": {
        "CHRONODRIVE_EMAIL": "your@email.com",
        "CHRONODRIVE_PASSWORD": "yourpassword",
        "CHRONODRIVE_STORE_ID": "1234"
      }
    }
  }
}
```

**Claude Desktop** — add the same block under `mcpServers` in `~/Library/Application Support/Claude/claude_desktop_config.json`.

**Cursor / Windsurf / Zed** — refer to each editor's MCP documentation; the server command and env vars are the same.

## Session caching

The bearer token is cached at `~/.chronodrive-mcp/session.json` and reused across calls. A 401 response triggers automatic re-authentication. Override the path with `CHRONODRIVE_SESSION_FILE`.

## Legal

This project uses Chronodrive's public frontend API (the same endpoints the website uses). It does not scrape HTML or bypass any access control. Use it for your own account only. Refer to Chronodrive's [CGU](https://www.chronodrive.com) for their terms of service.
