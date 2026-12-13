"""
Register project records and their ownership constraints in workspace metadata.

Insertion order is independent of titles and UUIDs. The two composite
foreign keys require both cited claims to belong to the objection's project.
Claim identity, ordering and link checks are enforced inside one transaction.

Examples
--------
>>> list(claim.c.keys())[:3]
['ordinal', 'project_id', 'id']
>>> sorted(len(key.elements) for key in objection.foreign_key_constraints)
[2, 2]
"""

import sqlalchemy as sa

from ...db import mappings


project = sa.Table(
    "project",
    mappings.metadata,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("name", sa.Text, nullable=False),
)
claim = sa.Table(
    "claim",
    mappings.metadata,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("project_id", sa.Uuid, sa.ForeignKey(project.c.id), nullable=False),
    sa.Column("id", sa.Uuid, nullable=False),
    sa.Column("premise", sa.Text, nullable=False),
    sa.Column("inference", sa.Text, nullable=False),
    sa.Column("conclusion", sa.Text, nullable=False),
    sa.Column("evidence", sa.JSON, nullable=False),
    sa.UniqueConstraint("project_id", "id"),
    sa.Index("ix_claim_history", "project_id", "ordinal"),
)
objection = sa.Table(
    "objection",
    mappings.metadata,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("project_id", sa.Uuid, nullable=False),
    sa.Column("id", sa.Uuid, nullable=False),
    sa.Column("claim_id", sa.Uuid, nullable=False),
    sa.Column("counterclaim_id", sa.Uuid),
    sa.Column("target", sa.Text, nullable=False),
    sa.Column("reason", sa.Text, nullable=False),
    sa.Column("evidence", sa.JSON, nullable=False),
    sa.UniqueConstraint("project_id", "id"),
    sa.ForeignKeyConstraint(["project_id", "claim_id"], [claim.c.project_id, claim.c.id]),
    sa.ForeignKeyConstraint(["project_id", "counterclaim_id"], [claim.c.project_id, claim.c.id]),
    sa.CheckConstraint("claim_id <> counterclaim_id"),
    sa.Index("ix_objection_history", "project_id", "ordinal"),
)
