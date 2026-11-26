"""Notification emails of the certification workflow (spec §3.2 and §15).

| Event                          | Who gets an email                          |
|--------------------------------|--------------------------------------------|
| A factory submits a request    | the factory (confirmation), every admin    |
| The admin records a decision   | the factory                                |

The emails are built inside the request, while the session is open, and sent
afterwards by FastAPI BackgroundTasks: a slow or broken SMTP server never delays
or fails the API answer. send_email never raises and logs every failure.
"""
from dataclasses import dataclass
from typing import List

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.application import Application
from app.models.application_status_history import ApplicationStatusHistory
from app.models.decision import Decision
from app.models.enums import ApplicationStatus, DecisionStatus, UserRole
from app.models.user import User
from app.services.email_service import send_email

DECISION_TEXT = {
    DecisionStatus.GRANTED: "certified",
    DecisionStatus.CONDITIONAL: "certified with conditions",
    DecisionStatus.REJECTED: "rejected",
    DecisionStatus.CORRECTIONS_REQUESTED: "returned to you for corrections",
}


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str


def send_all(emails: List[Email]) -> None:
    """Run by BackgroundTasks after the answer is sent."""
    for email in emails:
        send_email(email.to, email.subject, email.body)


def _link(path: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}"


def _standard_label(application: Application) -> str:
    version = application.standard_version
    return f"{version.standard.name} (version {version.version_number})"


def _active_admins(db: Session) -> List[User]:
    return (
        db.query(User)
        .filter(User.role == UserRole.ADMIN, User.is_active.is_(True))
        .order_by(User.id)
        .all()
    )


def submission_emails(db: Session, application: Application, resubmitted: bool) -> List[Email]:
    """Confirmation to the factory and a notification to each active admin."""
    factory = application.factory
    owner = factory.user
    standard = _standard_label(application)
    action = "submitted again after corrections" if resubmitted else "submitted"
    emails: List[Email] = []

    if owner is not None and owner.is_active:
        emails.append(Email(
            to=owner.email,
            subject=f"EcoCert AI: request #{application.id} received",
            body=(
                f"Hello {owner.name},\n\n"
                f"Your certification request #{application.id} for {standard} "
                f"has been {action}.\n"
                f"Its status is now \"Pending\": an administrator will start the analysis.\n\n"
                f"Follow your request here:\n{_link(f'/factory/requests/{application.id}')}\n"
            ),
        ))

    for admin in _active_admins(db):
        emails.append(Email(
            to=admin.email,
            subject=f"EcoCert AI: new request #{application.id} from {factory.name}",
            body=(
                f"Hello {admin.name},\n\n"
                f"{factory.name} ({factory.sector}, {factory.country}) has {action} "
                f"the certification request #{application.id} for {standard}.\n"
                f"The request is pending: no analysis starts until you launch it.\n\n"
                f"Open the requests:\n{_link('/admin/requests')}\n"
            ),
        ))
    return emails


def decision_emails(application: Application, decision: Decision) -> List[Email]:
    """Tells the factory about the administrator's decision."""
    owner = application.factory.user
    if owner is None or not owner.is_active:
        return []

    lines = [
        f"Hello {owner.name},\n",
        f"Your certification request #{application.id} for {_standard_label(application)} "
        f"has been {DECISION_TEXT[decision.decision]}.",
    ]
    if decision.valid_until is not None:
        lines.append(f"The certification is valid until {decision.valid_until:%Y-%m-%d}.")
    if application.status in (ApplicationStatus.CERTIFIED, ApplicationStatus.CONDITIONALLY_CERTIFIED):
        lines.append("Your factory now appears in the public directory of certified factories.")
    if application.status == ApplicationStatus.NEEDS_REVISION:
        lines.append("Update your documents, then submit the request again.")
    lines += [
        f"\nComment of the administrator:\n{decision.justification}\n",
        f"See the details here:\n{_link(f'/factory/requests/{application.id}')}\n",
    ]
    return [Email(
        to=owner.email,
        subject=f"EcoCert AI: decision on request #{application.id}",
        body="\n".join(lines),
    )]


def queue_submission_emails(db: Session, application_id: int, tasks: BackgroundTasks) -> None:
    """Called by the submit route after the commit."""
    application = db.get(Application, application_id)
    if application is None:
        return
    # A second move to PENDING means the factory sent it again after NEEDS_REVISION
    submissions = (
        db.query(ApplicationStatusHistory)
        .filter(
            ApplicationStatusHistory.application_id == application_id,
            ApplicationStatusHistory.to_status == ApplicationStatus.PENDING,
        )
        .count()
    )
    tasks.add_task(send_all, submission_emails(db, application, submissions > 1))


def queue_decision_emails(db: Session, decision: Decision, tasks: BackgroundTasks) -> None:
    """Called by the decision route after the commit."""
    application = db.get(Application, decision.application_id)
    if application is None:
        return
    tasks.add_task(send_all, decision_emails(application, decision))
