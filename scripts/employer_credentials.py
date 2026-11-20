"""Save credentials from a private local terminal. Password input is hidden."""
import argparse
import getpass
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select

from careerpilot.accounts import normalize_email, users
from careerpilot.employer_credentials import metadata, remove, save, workday_origin
from careerpilot.store import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('employer_url', help='Official Workday employer or posting URL')
    parser.add_argument('--remove', action='store_true', help='Remove the stored Workday sign-in')
    args = parser.parse_args()
    origin = workday_origin(args.employer_url)
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    load_dotenv(root / '.env')
    store = Store()
    try:
        account = normalize_email(input('CareerPilot account email: '))
        with store.engine.connect() as c:
            owner = c.execute(select(users.c.id).where(users.c.email == account)).scalar_one_or_none()
        if not owner:
            raise SystemExit('CareerPilot account not found')
        metadata.create_all(store.engine)
        if args.remove:
            print('Removed saved credentials.' if remove(store, owner, origin) else 'No saved credentials found.')
            return
        email = input('Workday account email: ').strip()
        password = getpass.getpass('Workday password: ')
        save(store, owner, origin, email, password)
        print('Saved encrypted employer credentials. Use the Workday notification to continue.')
    finally:
        store.engine.dispose()


if __name__ == '__main__':
    main()
