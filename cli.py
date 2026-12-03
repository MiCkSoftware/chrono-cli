"""Interface en ligne de commande pour Chronodrive."""

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from requests.exceptions import HTTPError, RequestException

from operations import run_operation


def positive_integer(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("entier strictement positif attendu")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="chrono-cli", description="Gérer son panier Chronodrive.")
    parser.add_argument("--env-file", type=Path, default=Path(".env"), help="Fichier de configuration")
    commands = parser.add_subparsers(dest="command", required=True)

    search = commands.add_parser("search", help="Rechercher des produits")
    search.add_argument("query", help="Terme de recherche")
    search.add_argument("--limit", dest="top_n", type=positive_integer, default=5)

    add = commands.add_parser("add", help="Ajouter un produit au panier")
    add.add_argument("product_id")
    add.add_argument("quantity", type=positive_integer, nargs="?", default=1)

    remove = commands.add_parser("remove", help="Retirer un produit du panier")
    remove.add_argument("product_id")

    commands.add_parser("cart", help="Afficher le panier")
    clear = commands.add_parser("clear", help="Vider le panier")
    clear.add_argument("--yes", action="store_true", required=True, help="Confirmer le vidage du panier")
    commands.add_parser("auth", help="Renouveler la session")

    arguments = vars(parser.parse_args(argv))
    command = arguments.pop("command")
    env_file = arguments.pop("env_file")
    if not env_file.is_file() and env_file != Path(".env"):
        parser.error(f"Fichier de configuration introuvable ({env_file})")
    load_dotenv(env_file)
    required = ("CHRONODRIVE_EMAIL", "CHRONODRIVE_PASSWORD", "CHRONODRIVE_STORE_ID")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        parser.error("Configuration manquante (" + ", ".join(missing) + ")")

    operation = {
        "search": "search",
        "add": "add_to_cart",
        "remove": "remove_from_cart",
        "cart": "get_cart",
        "clear": "reset_cart",
        "auth": "auth",
    }[command]
    try:
        result, status = run_operation(operation, arguments)
    except HTTPError as error:
        print(f"Chronodrive a répondu avec le code HTTP {error.response.status_code}.", file=sys.stderr)
        return 1
    except RequestException:
        print("La requête Chronodrive a échoué.", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        print("Impossible de lire la configuration, la session ou la réponse Chronodrive.", file=sys.stderr)
        return 1

    print(result, file=sys.stderr if status else sys.stdout)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
