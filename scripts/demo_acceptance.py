# -*- coding: utf-8 -*-
"""Live demonstration of the three acceptance criteria on PostgreSQL 16."""
import os, uuid
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker
from app.models import Base, Workstation
from app.service import create_workstation, generate_workstations, WorkstationError, DuplicateWorkstationError

url = os.environ["DATABASE_URL"]
engine = create_engine(url)
S = sessionmaker(bind=engine, expire_on_commit=False)
s = S()

ids = dict(org_id=uuid.uuid4(), site_id=uuid.uuid4(), space_unit_id=uuid.uuid4())
print("== demo on:", engine.dialect.name, "==")

# AC1: invalid code rejected
print("\n[AC1] saving a bad code must fail")
for bad in ["3F-A01-7", "3f-a01-07", "3FA01-07", "3F-A01-00"]:
    try:
        create_workstation(s, code=bad, **ids)
        print("  UNEXPECTED accepted:", bad)
    except WorkstationError as exc:
        print("  rejected %-10s -> %s" % (bad, type(exc).__name__))
count = s.execute(select(func.count()).select_from(Workstation).where(Workstation.space_unit_id==ids["space_unit_id"])).scalar_one()
print("  rows for unit after bad attempts:", count, "(expected 0)")

# AC2: batch of 8
print("\n[AC2] 8-workstation office -> 8 workstations")
r = generate_workstations(s, floor_no=3, unit_code="A01", count=8, **ids)
print("  requested=%d created=%d existed=%d" % (r.requested, r.created, r.existed))
print("  codes:", r.codes)
rows = s.execute(select(Workstation.code).where(Workstation.space_unit_id==ids["space_unit_id"]).order_by(Workstation.code)).scalars().all()
print("  rows in DB for unit:", len(list(rows)), "->", list(rows))

# AC3: repeat must not duplicate
print("\n[AC3] repeat generation must not duplicate")
r2 = generate_workstations(s, floor_no=3, unit_code="A01", count=8, **ids)
print("  second run requested=%d created=%d existed=%d" % (r2.requested, r2.created, r2.existed))
rows2 = s.execute(select(Workstation.code).where(Workstation.space_unit_id==ids["space_unit_id"])).scalars().all()
print("  rows after second run:", len(rows2), "distinct:", len(set(rows2)))

# cleanup
s.execute(Workstation.__table__.delete().where(Workstation.space_unit_id==ids["space_unit_id"]))
s.commit()
s.close()
print("\nDONE")
