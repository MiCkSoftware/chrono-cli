# chrono-cli

Search for products and manage your Chronodrive pickup cart from the terminal.

## Install

You need Python 3.11 or later.

```sh
git clone https://github.com/MiCkSoftware/chrono-cli.git
cd chrono-cli
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Stores and sign-in

```sh
chrono-cli list
chrono-cli list cesson
chrono-cli auth --store 1031
```

`list` returns the names and IDs from the [public Chronodrive store directory](https://www.chronodrive.com/magasins-chronodrive). It works before sign-in. Add a name or store ID to filter the results. Name matching ignores case and accents.

`auth` prompts for your Chronodrive email and hides the password as you type. If you omit `--store`, it prompts for a pickup store ID. Your credentials are used for that sign-in and are never saved. The CLI caches the bearer token, store and customer ID in `~/.chrono-cli/session.json` with owner-only permissions. Run `chrono-cli auth` again to renew an expired session or select a different store.

## Shopping

```sh
chrono-cli search "tomates cerises" --limit 5
chrono-cli cart
chrono-cli add PRODUCT_ID 2
chrono-cli remove PRODUCT_ID
chrono-cli clear --yes
```

Use the `productId` from the search results when adding or removing items. The default quantity is one. Failures produce a nonzero exit status.

### Product images

```sh
chrono-cli search "tomates cerises" --limit 3 --image
chrono-cli search "tomates cerises" --limit 3 --image --json
```

Search shows one card per product. With `--image`, each thumbnail appears directly below its product card. [Chafa](https://hpjansson.org/chafa/) is optional and is only needed to render thumbnails in the terminal. Chafa selects a supported graphics protocol such as Sixel, Kitty or iTerm2, with ANSI art as a fallback. On macOS, install it with `brew install chafa`. The CLI prints image URLs when redirected, when Chafa is unavailable, or when an image cannot be rendered. The JSON form adds `imageUrl` to each result (`null` when unavailable) and skips image downloads.

## Output for scripts and agents

Commands display Rich cards, tables, or status messages by default. Pass `--json` for JSON on stdout. Store listings are arrays, searches return `query` and `results` with a `description` for each product (`null` when unavailable), and carts return `items` and `total`, including for an empty cart. Prompts and errors go to stderr. Check the exit status before using the result.

```sh
chrono-cli list cesson --json
chrono-cli search "tomates cerises" --json
chrono-cli cart --json
```

This project is forked from [y-vex/chronodrive-mcp](https://github.com/y-vex/chronodrive-mcp). Open pull requests in the upstream repository for changes to its MCP server.
