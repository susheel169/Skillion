import argparse
import warnings
from getpass import GetPassWarning, getpass

from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.db import make_engine, make_session_factory
from app.models import UserRole
from app.schemas.user import RegistrationRequest
from app.services.accounts import EmailAlreadyRegistered, create_account

STAFF_ROLES = (UserRole.FACULTY, UserRole.PLACEMENT_OFFICER)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a Skillion staff account from a trusted administrator terminal.")
    parser.add_argument("--role", required=True, choices=[role.value for role in STAFF_ROLES])
    args = parser.parse_args()

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            full_name = input("Full name: ")
            email = input("Email address: ")
            password = getpass("Password (12–128 characters): ")
            confirmation = getpass("Confirm password: ")
    except (EOFError, KeyboardInterrupt, GetPassWarning):
        print("Use an interactive terminal with hidden password entry.")
        return 1
    if password != confirmation:
        print("Passwords do not match.")
        return 1

    try:
        data = RegistrationRequest(full_name=full_name, email=email, password=password)
        settings = Settings()
    except ValidationError as error:
        for issue in error.errors(include_input=False, include_context=False):
            print(f"{'.'.join(str(part) for part in issue['loc'])}: {issue['msg']}")
        return 1

    engine = make_engine(settings)
    try:
        with make_session_factory(engine)() as db:
            user = create_account(db, data, UserRole(args.role))
            print(f"Created {user.role.value} account for {user.email}.")
    except EmailAlreadyRegistered:
        print("An account already uses this email address.")
        return 1
    except OperationalError:
        print("Could not connect to PostgreSQL. Check the database service and backend/.env.")
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
