"""seed massifs and tags (data only, T-1.5)

The API has no endpoint that creates them (docs/contracts/api/trails.md), so every database gets the same fixed rows.

Revision ID: b7e2c4a91f3d
Revises: 4cbec8b7d9b2
Create Date: 2026-12-20 21:20:00

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

# revision identifiers, used by Alembic.
revision = 'b7e2c4a91f3d'
down_revision = '4cbec8b7d9b2'
branch_labels = None
depends_on = None

MASSIFS = ('Stara planina', 'Kopaonik', 'Tara', 'Zlatibor')
TAGS = ('marked', 'water_source', 'mountain_hut', 'child_friendly', 'pets_allowed')

massifs = sa.table('massifs', sa.column('id', sa.Integer), sa.column('name', sa.String))
tags = sa.table('tags', sa.column('id', sa.Integer), sa.column('code', sa.String))
trails = sa.table('trails', sa.column('massif_id', sa.Integer))
trail_tags = sa.table('trail_tags', sa.column('tag_id', sa.Integer))


def upgrade():
    op.execute(insert(massifs).values([{'name': name} for name in MASSIFS]).on_conflict_do_nothing())
    op.execute(insert(tags).values([{'code': code} for code in TAGS]).on_conflict_do_nothing())


def downgrade():
    # Rows that trails already use stay: removing them would delete data (or be refused by the foreign key).
    op.execute(
        massifs.delete().where(
            massifs.c.name.in_(MASSIFS), ~sa.exists().where(trails.c.massif_id == massifs.c.id)
        )
    )
    op.execute(tags.delete().where(tags.c.code.in_(TAGS), ~sa.exists().where(trail_tags.c.tag_id == tags.c.id)))
