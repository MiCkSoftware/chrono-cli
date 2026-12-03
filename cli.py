"""Command-line interface for Chronodrive."""

import argparse
import json
import shutil
import subprocess
import sys
import warnings
from getpass import GetPassWarning, getpass

import requests
from requests.exceptions import HTTPError, RequestException
from rich.console import Console
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from client import SessionError, authenticate
from operations import run_operation


def positive_integer(value: str) -> int:
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected a positive integer") from error
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def render_result(console: Console, command: str, result: list | dict) -> None:
    if command == "list":
        if not result:
            console.print("No matching stores.")
            return
        table = Table()
        table.add_column("Store ID", style="cyan", no_wrap=True)
        table.add_column("Store")
        for store in result:
            table.add_row(Text(store["id"]), Text(store["name"]))
        console.print(table)
    elif command == "search":
        if not result["results"]:
            console.print(f'No products found for "{result["query"]}".')
            return
        products = result["results"]
        chafa = shutil.which("chafa") if "imageUrl" in products[0] and console.is_terminal else None
        for index, product in enumerate(products):
            if index:
                console.print()
            console.print(Rule(Text(product["name"], style="bold"), align="left", style="dim"))
            stock = product["stock"].replace("_", " ").capitalize()
            flags = ", ".join(flag for flag, enabled in product["flags"].items() if enabled)
            fields = (
                ("ID", product["productId"]),
                ("Brand", product["brand"]),
                ("Size", product["size"]),
                ("Price", product["price"] or "Unavailable"),
                ("Unit price", product["pricePerKg"]),
                ("Stock", f'{stock} ({product["remainingStock"]})'),
                ("Flags", flags),
            )
            details = Text("  ·  ").join(
                Text.assemble((f"{label} ", "dim"), (value, "bold green" if label == "Price" else ""))
                for label, value in fields
                if value
            )
            console.print(details)
            if product["description"]:
                console.print()
                console.print(Text.assemble(("Description ", "dim"), product["description"]))

            if "imageUrl" not in product:
                continue
            image_url = product["imageUrl"]
            console.print()
            if not image_url:
                console.print("No product image available.", style="dim")
                continue
            if chafa:
                try:
                    response = requests.get(image_url, timeout=8)
                    response.raise_for_status()
                    console.file.flush()
                    subprocess.run(
                        [chafa, f"--size={min(32, console.width)}x14", "--animate=off", "-"],
                        input=response.content, stdout=console.file, stderr=subprocess.DEVNULL,
                        timeout=12, check=True,
                    )
                    continue
                except (RequestException, OSError, subprocess.SubprocessError):
                    pass
            console.print(Text(image_url))
    elif command == "cart":
        if not result["items"]:
            console.print("The cart is empty.")
            return
        table = Table()
        table.add_column("Product ID", style="cyan", no_wrap=True)
        table.add_column("Product")
        table.add_column("Size")
        table.add_column("Qty", justify="right", no_wrap=True)
        table.add_column("Unit price", justify="right", no_wrap=True)
        for item in result["items"]:
            name = " · ".join(filter(None, (item["name"], item["brand"])))
            table.add_row(
                Text(item["productId"]), Text(name), Text(item["size"]),
                Text(str(item["quantity"])), Text(item["price"] or "—"),
            )
        console.print(table)
        console.print(f'Total {result["total"]}', style="bold")
    elif command == "auth":
        console.print(f'Signed in for store {result["store_id"]}.', style="green")
    elif command == "clear":
        console.print(
            f'Removed {result["removed"]} cart item(s), {result["failed"]} failed.',
            style="red" if result["failed"] else "green",
        )
    else:
        messages = {
            "add": ("Added to the cart.", "Could not add the product."),
            "remove": ("Removed from the cart.", "Could not remove the product."),
        }
        success, failure = messages[command]
        console.print(success if result["ok"] else failure, style="green" if result["ok"] else "red")


def main(argv: list[str] | None = None) -> int:
    output_options = argparse.ArgumentParser(add_help=False)
    output_options.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                                help="Print machine-readable JSON")
    parser = argparse.ArgumentParser(
        prog="chrono-cli", description="Manage your Chronodrive cart.", parents=[output_options],
    )
    commands = parser.add_subparsers(dest="command", required=True)

    search = commands.add_parser("search", parents=[output_options], help="Search for products")
    search.add_argument("query", help="Search term")
    search.add_argument("--limit", dest="top_n", type=positive_integer, default=5)
    search.add_argument("--image", action="store_true", help="Show product thumbnails or include their URLs in JSON")

    add = commands.add_parser("add", parents=[output_options], help="Add a product to your cart")
    add.add_argument("product_id")
    add.add_argument("quantity", type=positive_integer, nargs="?", default=1)

    remove = commands.add_parser("remove", parents=[output_options], help="Remove a product from your cart")
    remove.add_argument("product_id")

    commands.add_parser("cart", parents=[output_options], help="Show your cart")
    clear = commands.add_parser("clear", parents=[output_options], help="Empty your cart")
    clear.add_argument("--yes", action="store_true", required=True, help="Confirm that you want to empty your cart")
    auth = commands.add_parser("auth", parents=[output_options], help="Sign in with your Chronodrive account")
    auth.add_argument("--store", type=positive_integer, metavar="ID", help="Pickup store ID from chrono-cli list")
    stores = commands.add_parser("list", parents=[output_options], help="List Chronodrive stores and their IDs")
    stores.add_argument("query", nargs="*", help="Filter by store name or ID")

    arguments = vars(parser.parse_args(argv))
    command = arguments.pop("command")
    json_output = arguments.pop("json", False)
    console = Console(markup=False, highlight=False)
    errors = Console(stderr=True, markup=False, highlight=False)
    try:
        if command == "auth":
            store_id = arguments["store"]
            if store_id is None:
                store_id = positive_integer(errors.input("Pickup store ID (see chrono-cli list): ", markup=False))
            email = errors.input("Chronodrive email: ", markup=False).strip()
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                password = getpass("Chronodrive password: ", stream=sys.stderr)
            if not email or not password:
                raise SessionError("Email and password are required.")
            session = authenticate(email, password, str(store_id))
            result, status = {"store_id": session["store_id"]}, 0
        else:
            result, status = run_operation(command, arguments)
    except (EOFError, GetPassWarning):
        errors.print("Run chrono-cli auth from an interactive terminal.", style="red")
        return 1
    except argparse.ArgumentTypeError:
        errors.print("Enter a positive store ID from chrono-cli list.", style="red")
        return 2
    except SessionError as error:
        errors.print(error, style="red")
        return 1
    except HTTPError as error:
        code = error.response.status_code
        message = f"Chronodrive returned HTTP {code}."
        if code == 401 and command not in {"auth", "list"}:
            message += " Run chrono-cli auth again."
        errors.print(message, style="red")
        return 1
    except RequestException:
        errors.print("The request to Chronodrive failed.", style="red")
        return 1
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        errors.print("Could not read the Chronodrive session or response.", style="red")
        return 1
    except KeyboardInterrupt:
        return 130

    if json_output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        render_result(errors if status else console, command, result)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
