"""
Freeze the standalone project layouts used before shared workspaces.

This historical DDL snapshot supports exact compatibility checks, reads
and the additive version 1 to 2 upgrade. It never registers a table in
the live workspace or opens a database. Version 1 omits the link table.
"""

import sqlalchemy as sa


_snapshot = sa.MetaData()

project = sa.Table(
    "project",
    _snapshot,
    sa.Column("slot", sa.Integer, sa.CheckConstraint("slot = 1"), primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("name", sa.Text, nullable=False),
)
claim = sa.Table(
    "claim",
    _snapshot,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("premise", sa.Text, nullable=False),
    sa.Column("inference", sa.Text, nullable=False),
    sa.Column("conclusion", sa.Text, nullable=False),
    sa.Column("evidence", sa.JSON, nullable=False),
)
objection = sa.Table(
    "objection",
    _snapshot,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("claim_id", sa.Uuid, sa.ForeignKey(claim.c.id), nullable=False, index=True),
    sa.Column("target", sa.Text, nullable=False),
    sa.Column("reason", sa.Text, nullable=False),
    sa.Column("evidence", sa.JSON, nullable=False),
)
objection_counterclaim = sa.Table(
    "objection_counterclaim",
    _snapshot,
    sa.Column("objection_id", sa.Uuid, sa.ForeignKey(objection.c.id), primary_key=True),
    sa.Column("counterclaim_id", sa.Uuid, sa.ForeignKey(claim.c.id), nullable=False, index=True),
)
