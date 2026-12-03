"""Command-line interface for Chronodrive."""

import argparse
import sys
import warnings
from getpass import GetPassWarning, getpass

from requests.exceptions import HTTPError, RequestException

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="chrono-cli", description="Manage your Chronodrive cart.")
    commands = parser.add_subparsers(dest="command", required=True)

    search = commands.add_parser("search", help="Search for products")
    search.add_argument("query", help="Search term")
    search.add_argument("--limit", dest="top_n", type=positive_integer, default=5)

    add = commands.add_parser("add", help="Add a product to your cart")
    add.add_argument("product_id")
    add.add_argument("quantity", type=positive_integer, nargs="?", default=1)

    remove = commands.add_parser("remove", help="Remove a product from your cart")
    remove.add_argument("product_id")

    commands.add_parser("cart", help="Show your cart")
    clear = commands.add_parser("clear", help="Empty your cart")
    clear.add_argument("--yes", action="store_true", required=True, help="Confirm that you want to empty your cart")
    auth = commands.add_parser("auth", help="Sign in with your Chronodrive account")
    auth.add_argument("--store", type=positive_integer, metavar="ID", help="Pickup store ID from chrono-cli list")
    stores = commands.add_parser("list", help="List Chronodrive stores and their IDs")
    stores.add_argument("query", nargs="*", help="Filter by store name or ID")

    arguments = vars(parser.parse_args(argv))
    command = arguments.pop("command")
    try:
        if command == "auth":
            store_id = arguments["store"]
            if store_id is None:
                store_id = positive_integer(input("Pickup store ID (see chrono-cli list): "))
            email = input("Chronodrive email: ").strip()
            with warnings.catch_warnings():
                warnings.simplefilter("error", GetPassWarning)
                password = getpass("Chronodrive password: ")
            if not email or not password:
                raise SessionError("Email and password are required.")
            session = authenticate(email, password, str(store_id))
            print(f"Signed in for store {session['store_id']}.")
            return 0
        result, status = run_operation(command, arguments)
    except (EOFError, GetPassWarning):
        print("Run chrono-cli auth from an interactive terminal.", file=sys.stderr)
        return 1
    except argparse.ArgumentTypeError:
        print("Enter a positive store ID from chrono-cli list.", file=sys.stderr)
        return 2
    except SessionError as error:
        print(error, file=sys.stderr)
        return 1
    except HTTPError as error:
        code = error.response.status_code
        message = f"Chronodrive returned HTTP {code}."
        if code == 401 and command not in {"auth", "list"}:
            message += " Run chrono-cli auth again."
        print(message, file=sys.stderr)
        return 1
    except RequestException:
        print("The request to Chronodrive failed.", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        print("Could not read the Chronodrive session or response.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130

    print(result, file=sys.stderr if status else sys.stdout)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
