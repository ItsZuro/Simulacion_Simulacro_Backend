"""Create a trusted operator or test participant without a public admin endpoint."""
import argparse
from getpass import getpass

from fastapi import HTTPException

from app.core.account_auth import create_account
from app.core.database import SessionLocal


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("--role", choices=["participant", "admin"], default="participant")
    args = parser.parse_args()
    password = getpass("Contrasena (minimo 12 caracteres): ")
    if password != getpass("Confirmar contrasena: "):
        parser.error("Las contrasenas no coinciden")
    with SessionLocal() as db:
        try:
            account = create_account(db, args.username, password, args.role)
        except HTTPException as exc:
            parser.error(str(exc.detail))
        print(f"Cuenta creada: {account.username} ({account.role})")


if __name__ == "__main__":
    main()
