"""Shared request reservations across the ranking and form worker processes."""
import asyncio
import time
from sqlalchemy import Column, Float, MetaData, String, Table, insert, select, update
from sqlalchemy.exc import IntegrityError
from careerpilot.store import Store

metadata = MetaData()
slots = Table('model_request_slots', metadata, Column('id', String, primary_key=True),
              Column('available', Float, nullable=False))


def reserve(slot='gemini', spacing=6):
    store = Store()
    metadata.create_all(store.engine)
    try:
        with store.engine.begin() as connection:
            connection.execute(insert(slots).values(id=slot, available=0))
    except IntegrityError:
        pass
    while True:
        with store.engine.begin() as connection:
            previous = connection.execute(select(slots.c.available).where(slots.c.id == slot)).scalar_one()
            start = max(time.time(), previous)
            changed = connection.execute(update(slots).where(
                slots.c.id == slot, slots.c.available == previous).values(available=start+spacing))
            if changed.rowcount == 1:
                store.engine.dispose()
                return max(0, start-time.time())


def wait_for_slot(slot='gemini', spacing=6):
    time.sleep(reserve(slot, spacing))


async def wait_for_slot_async():
    delay = await asyncio.to_thread(reserve)
    await asyncio.sleep(delay)
