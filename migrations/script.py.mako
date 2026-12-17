""" ${message} """
from alembic import op
import sqlalchemy as sa
import backend.models

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}

def upgrade():
    ${upgrades}

def downgrade():
    ${downgrades}
