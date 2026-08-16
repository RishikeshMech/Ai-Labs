import threading
import time
from datetime import datetime
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.session import LabSession, LabActivityEvent
from app.core.config import settings
from app.services.lab_session_service import submit_session
from app.models.user import User

def sweep_once():
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        # Find sessions needing WARNING
        warning_sessions = db.query(LabSession).filter(
            LabSession.status == "ACTIVE",
            LabSession.warning_at != None,
            LabSession.warning_at <= now,
            LabSession.expires_at > now
        ).all()
        for sess in warning_sessions:
            # Transition to WARNING with optimistic locking
            # Use version check: reload and update if still ACTIVE
            fresh = db.query(LabSession).filter(LabSession.id == sess.id, LabSession.status == "ACTIVE", LabSession.version == sess.version).first()
            if fresh:
                fresh.status = "WARNING"
                fresh.version += 1
                db.add(LabActivityEvent(session_id=fresh.id, type="SESSION_WARNING", payload={"warningAt": str(fresh.warning_at)}, occurred_at=now))
                db.commit()
                print(f"[Sweep] Session {sess.id} -> WARNING")

        # Find expired sessions
        expired = db.query(LabSession).filter(
            LabSession.status.in_(["ACTIVE","WARNING","CREATED"]),
            LabSession.expires_at <= now
        ).all()
        for sess in expired:
            # Try to auto-submit; handles race with manual submit via version check
            try:
                # Need a synthetic system user to submit
                system_user = User(id=sess.student_id, email="system@sweep.local", name="System", role="STUDENT")
                # Re-fetch with lock
                fresh = db.query(LabSession).filter(LabSession.id == sess.id, LabSession.version == sess.version).first()
                if fresh and fresh.status in ("ACTIVE","WARNING","CREATED"):
                    print(f"[Sweep] Auto-expiring session {sess.id}")
                    # submit_session will handle transition to EXPIRED and create result
                    # Need independent session to avoid nested transaction issues?
                    db2 = SessionLocal()
                    try:
                        submit_session(sess.id, system_user, db2, trigger_type="AUTO_ON_EXPIRY")
                    except Exception as e:
                        print(f"[Sweep] auto-submit failed for {sess.id}: {e}")
                        # Fallback: just mark expired without scoring?
                        fresh2 = db2.query(LabSession).filter(LabSession.id == sess.id).first()
                        if fresh2 and fresh2.status in ("ACTIVE","WARNING","CREATED"):
                            fresh2.status = "EXPIRED"
                            fresh2.submitted_at = now
                            fresh2.version += 1
                            db2.add(LabActivityEvent(session_id=fresh2.id, type="SESSION_EXPIRED", payload={"auto": True}, occurred_at=now))
                            db2.commit()
                    finally:
                        db2.close()
                    # Clear cache for poller
                    from app.services.activity_poller import _last_snapshots
                    _last_snapshots.pop(sess.id, None)
            except Exception as e:
                print(f"[Sweep] error expiring {sess.id}: {e}")
                db.rollback()
        # Commit warnings
        db.commit()
    except Exception as e:
        print(f"[Sweep] sweep error: {e}")
        db.rollback()
    finally:
        db.close()

def sweep_loop(stop_event: threading.Event):
    interval = settings.sweep_interval_seconds
    poll_interval = settings.poll_interval_seconds
    last_poll = time.time()
    while not stop_event.is_set():
        try:
            sweep_once()
            # Also poll activities every poll_interval
            if time.time() - last_poll >= poll_interval:
                try:
                    from app.services.activity_poller import poll_all_sessions
                    poll_all_sessions()
                except Exception as e:
                    print(f"[Poll] error: {e}")
                last_poll = time.time()
        except Exception as e:
            print(f"[Sweep] loop error: {e}")
        # Wait
        stop_event.wait(interval)

_sweep_thread = None
_stop_event = None

def start_sweep_scheduler():
    global _sweep_thread, _stop_event
    if _sweep_thread and _sweep_thread.is_alive():
        return
    _stop_event = threading.Event()
    _sweep_thread = threading.Thread(target=sweep_loop, args=(_stop_event,), daemon=True, name="lab-sweep")
    _sweep_thread.start()
    print(f"[Sweep] Started with interval {settings.sweep_interval_seconds}s poll {settings.poll_interval_seconds}s")

def stop_sweep_scheduler():
    global _stop_event
    if _stop_event:
        _stop_event.set()
