import time
from datetime import datetime, timezone
from sqlalchemy import select, update
from apscheduler.schedulers.background import BackgroundScheduler
from .db import init, Session, Job, Config, now, settings, ROOT
from .collector import run_job
from .discovery import enqueue_discovery

def schedule_refresh():
    with Session() as s:
        # Token activation must trigger a first discovery independently of refresh time.
        discovery=s.get(Config,'discovery_schedule')
        discovery_due=not discovery or (datetime.now(timezone.utc)-datetime.fromisoformat(discovery.value['last_queued'])).total_seconds()>=settings.radar_interval_hours*3600
        if settings.github_token and discovery_due:
            enqueue_discovery(s); s.commit()
        if not s.scalar(select(Job).where(Job.state.in_(['queued','running']))):
            state=s.get(Config,'schedule')
            if state and (datetime.now(timezone.utc)-datetime.fromisoformat(state.value['last_queued'])).total_seconds()<settings.radar_interval_hours*3600: return
            s.add(Job(query='@refresh'))
            # Unauthenticated sessions only refresh tracked repositories to conserve quota.
            s.merge(Config(key='schedule',value={'last_queued':now()})); s.commit()

def main():
    init()
    # One worker per installation. OS file lock also releases after a crash.
    import msvcrt
    from .db import ROOT
    lock=open(ROOT/'data/worker.lock','a+b'); lock.seek(0); lock.write(b'0'); lock.flush(); lock.seek(0)
    try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    except OSError: raise SystemExit('另一个采集 Worker 已在运行')
    with Session() as s:
        s.execute(update(Job).where(Job.state=='running').values(state='interrupted',finished_at=now())); s.commit()
    scheduler=BackgroundScheduler(timezone='UTC')
    scheduler.add_job(schedule_refresh,'interval',minutes=1,max_instances=1,coalesce=True)
    scheduler.start()
    schedule_refresh()
    try:
        while True:
            with Session() as s:
                s.merge(Config(key='worker',value={'heartbeat':now(),'interval_hours':settings.radar_interval_hours})); s.commit()
                j=s.scalar(select(Job).where(Job.state=='queued').order_by(Job.id)); jid=j.id if j else None
            if jid: run_job(jid)
            else: time.sleep(3)
    finally: scheduler.shutdown(); lock.close()
if __name__=='__main__': main()
