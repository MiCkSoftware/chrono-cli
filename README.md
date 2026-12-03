# chrono-cli

Search for products and manage your Chronodrive pickup cart from the terminal.

## Install

You need Python 3.11 or later. Browser sign-in requires a graphical desktop and the Playwright build of Chromium.

```sh
git clone https://github.com/MiCkSoftware/chrono-cli.git
cd chrono-cli
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
python -m playwright install chromium
```

## Stores and sign-in

```sh
chrono-cli list
chrono-cli auth
```

`list` returns the names and IDs from the [public Chronodrive store directory](https://www.chronodrive.com/magasins-chronodrive) as JSON. It works before sign-in.

`auth` opens Chronodrive in a temporary Chromium session. Sign in on the website, select a pickup store, and open the cart. The CLI closes the browser when the session is ready. It saves the selected store and the active session token in `~/.chrono-cli/session.json` with owner-only permissions. You enter your email and password on the Chronodrive website. To wait for a specific store, use its ID from the directory, for example `chrono-cli auth --store 1031`. Run `chrono-cli auth` again to switch stores or renew an expired session.

## Shopping

```sh
chrono-cli search "tomates cerises" --limit 5
chrono-cli cart
chrono-cli add PRODUCT_ID 2
chrono-cli remove PRODUCT_ID
chrono-cli clear --yes
```

Use the `productId` from the search results when adding or removing items. The default quantity is one. Search results and nonempty carts are printed as JSON. Failures produce a nonzero exit status.

This project is forked from [y-vex/chronodrive-mcp](https://github.com/y-vex/chronodrive-mcp). Open pull requests in the upstream repository for changes to its MCP server.
