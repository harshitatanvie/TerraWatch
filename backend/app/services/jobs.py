from sqlalchemy.orm import Session

from app.models import BackgroundJob


def create_job(db: Session, job_type: str, message: str = "Queued", created_by_id: str | None = None) -> BackgroundJob:
    job = BackgroundJob(
        job_type=job_type,
        status="QUEUED",
        progress_pct=0,
        message=message,
        created_by_id=created_by_id,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def update_job(
    db: Session,
    job_id: str,
    status: str,
    progress_pct: int,
    message: str = "",
    result: dict | None = None,
    error_message: str | None = None,
) -> None:
    job = db.get(BackgroundJob, job_id)
    if not job:
        return
    job.status = status
    job.progress_pct = progress_pct
    if message:
        job.message = message
    if result is not None:
        job.result = result
    if error_message is not None:
        job.error_message = error_message
    db.commit()
