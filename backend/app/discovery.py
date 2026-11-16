import json
from sqlalchemy import select
from .db import ROOT, Job, Config, now

def enqueue_discovery(session):
    """Queue each configured query once without duplicating active jobs."""
    active=set(session.scalars(select(Job.query).where(Job.state.in_(['queued','running']))))
    queued=[]
    for query in json.loads((ROOT/'config/discovery_queries.json').read_text(encoding='utf-8')):
        if query not in active:
            job=Job(query=query); session.add(job); queued.append(job)
    session.merge(Config(key='discovery_schedule',value={'last_queued':now()}))
    session.flush()
    return [job.id for job in queued]
