"""Initial local schema. Applied to existing MVP tables with checkfirst."""
from alembic import op
import sqlalchemy as sa
revision='0001'
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    metadata=sa.MetaData()
    tables={
      'repositories':[sa.Column('id',sa.Integer,primary_key=True),sa.Column('full_name',sa.String,nullable=False,index=True),sa.Column('data',sa.JSON,nullable=False),sa.Column('readme',sa.Text,nullable=False),sa.Column('category',sa.String,nullable=False,index=True),sa.Column('manual_category',sa.Boolean,nullable=False),sa.Column('favorite',sa.Boolean,nullable=False),sa.Column('notes',sa.Text,nullable=False),sa.Column('research_status',sa.String,nullable=False),sa.Column('collected_at',sa.String,nullable=False)],
      'snapshots':[sa.Column('id',sa.Integer,primary_key=True),sa.Column('repo_id',sa.Integer,nullable=False,index=True),sa.Column('day',sa.String,nullable=False),sa.Column('data',sa.JSON,nullable=False),sa.UniqueConstraint('repo_id','day')],
      'jobs':[sa.Column('id',sa.Integer,primary_key=True),sa.Column('query',sa.String,nullable=False),sa.Column('state',sa.String,nullable=False),sa.Column('created_at',sa.String,nullable=False),sa.Column('finished_at',sa.String),sa.Column('progress',sa.Integer,nullable=False),sa.Column('logs',sa.JSON,nullable=False)],
      'api_cache':[sa.Column('key',sa.String,primary_key=True),sa.Column('etag',sa.String,nullable=False),sa.Column('body',sa.JSON,nullable=False)],
      'config':[sa.Column('key',sa.String,primary_key=True),sa.Column('value',sa.JSON,nullable=False)],
      'score_results':[sa.Column('id',sa.Integer,primary_key=True),sa.Column('repo_id',sa.Integer,nullable=False,index=True),sa.Column('calculated_at',sa.String,nullable=False),sa.Column('result',sa.JSON,nullable=False)],
    }
    for name,columns in tables.items(): sa.Table(name,metadata,*columns)
    metadata.create_all(op.get_bind(),checkfirst=True)
def downgrade():
    raise RuntimeError('Initial schema downgrade is intentionally disabled; restore an explicit backup instead.')
