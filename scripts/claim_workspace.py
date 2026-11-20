"""Create the original owner's account and attach existing CareerPilot records."""
import getpass
from pathlib import Path
import os

from dotenv import load_dotenv
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from careerpilot import accounts
from careerpilot.job_pool import JobPool, workspace
from careerpilot.store import Store, run_owners, runs

ROOT = Path(__file__).resolve().parents[1]


def main():
    os.chdir(ROOT)
    load_dotenv(ROOT / ".env")
    email = input("Original workspace owner's login email: ")
    password = getpass.getpass("New account password (12–256 characters): ")
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords differ.")
    store = Store()
    try:
        JobPool(store)
        accounts.metadata.create_all(store.engine)
        with store.engine.begin() as connection:
            owner = connection.execute(select(workspace.c.id).where(workspace.c.id == "owner")).first()
            if owner is None:
                raise SystemExit("There is no unclaimed legacy workspace.")
            user_id = accounts.create_account(connection, email, password)
            claimed = connection.execute(update(workspace).where(workspace.c.id == "owner").values(id=user_id))
            if claimed.rowcount != 1:
                raise SystemExit("Another account has already claimed this workspace.")
            connection.execute(insert(run_owners).from_select(
                ["run_id", "user_id"],
                select(runs.c.id, workspace.c.id).where(
                    workspace.c.id == user_id, ~runs.c.id.in_(select(run_owners.c.run_id)),
                ),
            ))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except IntegrityError:
        raise SystemExit("Use an email that has not already been registered.") from None
    finally:
        store.engine.dispose()
    print("Workspace assigned. Sign in to CareerPilot with the account you just created.")


if __name__ == "__main__":
    main()
