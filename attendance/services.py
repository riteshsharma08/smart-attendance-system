import base64
import hashlib
import hmac
import io
import secrets
import uuid
from dataclasses import dataclass
from decimal import Decimal

import qrcode
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from academics.models import FacultyAssignment, StudentEnrolment, Subject
from accounts.models import FacultyProfile, StudentProfile, User
from attendance.models import AttendanceRecord, AttendanceSession, SystemSetting
from audit.models import AuditLog
from audit.services import log_audit_event
from core.ratelimit import is_rate_limited


@dataclass
class AttendanceSubmissionResult:
    accepted: bool
    code: str
    message: str
    record: AttendanceRecord | None = None
    session: AttendanceSession | None = None


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def derive_session_token(public_id: uuid.UUID, token_nonce: str) -> str:
    """
    Derive a high-entropy URL-safe session token via HMAC-SHA256 using SECRET_KEY
    and a per-rotation random nonce so raw tokens do not need to be stored in the DB.
    """
    digest = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        f"{public_id}:{token_nonce}".encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def build_scan_url(request, session: AttendanceSession, raw_token: str) -> str:
    path = reverse("attendance:scan")
    query = f"?session={session.public_id}&token={raw_token}"
    app_url = getattr(settings, "APP_URL", "").strip().rstrip("/")
    if request is not None:
        url = request.build_absolute_uri(f"{path}{query}")
        host = request.get_host().split(":")[0]
        if app_url.startswith("https://") and host.endswith(".run.app") and url.startswith("http://"):
            return f"https://{url[len('http://'):]}"
        if app_url and host in ("localhost", "127.0.0.1"):
            return f"{app_url}{path}{query}"
        return url
    if app_url:
        return f"{app_url}{path}{query}"
    return f"{path}{query}"


def generate_qr_png_bytes(payload_url: str) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=4,
    )
    qr.add_data(payload_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def generate_qr_data_uri(payload_url: str) -> str:
    encoded = base64.b64encode(generate_qr_png_bytes(payload_url)).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def faculty_is_assigned_to_subject(faculty_profile: FacultyProfile, subject: Subject) -> bool:
    return FacultyAssignment.objects.filter(
        faculty=faculty_profile,
        subject=subject,
        is_active=True,
    ).exists()


def create_attendance_session(
    *,
    faculty_profile: FacultyProfile,
    subject: Subject,
    start_time,
    expiry_time,
    title: str = "",
    rotation_interval_seconds: int | None = None,
    actor=None,
    request=None,
) -> AttendanceSession:
    if not faculty_profile.user.is_active or faculty_profile.user.role != User.Role.FACULTY:
        raise PermissionDenied("Only active faculty users can create attendance sessions.")
    if not subject.is_active:
        raise ValidationError("Cannot start a session for an inactive subject.")
    if not faculty_is_assigned_to_subject(faculty_profile, subject):
        raise PermissionDenied("You are not assigned to this subject.")
    if expiry_time <= start_time:
        raise ValidationError("Session expiry time must be after start time.")

    sys_setting = SystemSetting.get_solo()
    rotation = (
        sys_setting.default_qr_rotation_seconds
        if rotation_interval_seconds is None
        else max(0, int(rotation_interval_seconds))
    )

    public_id = uuid.uuid4()
    token_nonce = secrets.token_urlsafe(24)
    raw_token = derive_session_token(public_id, token_nonce)
    token_hash = hash_token(raw_token)

    with transaction.atomic():
        session = AttendanceSession.objects.create(
            public_id=public_id,
            subject=subject,
            faculty=faculty_profile,
            title=title.strip(),
            start_time=start_time,
            expiry_time=expiry_time,
            status=AttendanceSession.Status.OPEN,
            token_hash=token_hash,
            token_nonce=token_nonce,
            rotation_interval_seconds=rotation,
            token_rotated_at=timezone.now(),
        )

    log_audit_event(
        event_type=AuditLog.EventType.SESSION_CREATED,
        summary=f"Created attendance session for {subject.code}",
        actor=actor or faculty_profile.user,
        related_object_type="AttendanceSession",
        related_object_id=session.id,
        details={
            "subject_code": subject.code,
            "start_time": session.start_time.isoformat(),
            "expiry_time": session.expiry_time.isoformat(),
            "rotation_interval_seconds": rotation,
        },
        request=request,
    )
    return session


def get_or_rotate_active_token(
    session: AttendanceSession,
    *,
    force: bool = False,
    actor=None,
    request=None,
) -> tuple[AttendanceSession, str | None, bool]:
    """
    Return (session, raw_token_or_none, was_rotated).
    Rotates the token server-side if forced or if rotation_interval_seconds has elapsed.
    """
    now = timezone.now()
    if session.status != AttendanceSession.Status.OPEN or session.is_expired(now):
        return session, None, False

    should_rotate = force or (
        session.rotation_interval_seconds > 0
        and (now - session.token_rotated_at).total_seconds() >= session.rotation_interval_seconds
    )
    if not should_rotate:
        return session, derive_session_token(session.public_id, session.token_nonce), False

    with transaction.atomic():
        locked = AttendanceSession.objects.select_for_update().get(pk=session.pk)
        now = timezone.now()
        if locked.status != AttendanceSession.Status.OPEN or locked.is_expired(now):
            return locked, None, False
        still_needs = force or (
            locked.rotation_interval_seconds > 0
            and (now - locked.token_rotated_at).total_seconds() >= locked.rotation_interval_seconds
        )
        if not still_needs:
            return locked, derive_session_token(locked.public_id, locked.token_nonce), False

        new_nonce = secrets.token_urlsafe(24)
        raw_token = derive_session_token(locked.public_id, new_nonce)
        locked.token_nonce = new_nonce
        locked.token_hash = hash_token(raw_token)
        locked.token_rotated_at = now
        locked.save(update_fields=["token_nonce", "token_hash", "token_rotated_at", "updated_at"])

    log_audit_event(
        event_type=AuditLog.EventType.QR_ROTATED,
        summary=f"Rotated QR token for {locked.subject.code} session #{locked.id}",
        actor=actor,
        related_object_type="AttendanceSession",
        related_object_id=locked.id,
        details={"subject_code": locked.subject.code, "forced": force},
        request=request,
    )
    return locked, raw_token, True


def close_attendance_session(
    session: AttendanceSession,
    *,
    actor,
    request=None,
) -> AttendanceSession:
    if not (actor.is_admin_role or (actor.is_faculty_role and session.faculty.user_id == actor.id)):
        raise PermissionDenied("You do not have permission to close this session.")
    if session.status == AttendanceSession.Status.CLOSED:
        return session
    if session.status == AttendanceSession.Status.CANCELLED:
        raise ValidationError("Cancelled sessions cannot be closed.")

    with transaction.atomic():
        session.status = AttendanceSession.Status.CLOSED
        session.closed_at = timezone.now()
        session.save(update_fields=["status", "closed_at", "updated_at"])

    log_audit_event(
        event_type=AuditLog.EventType.SESSION_CLOSED,
        summary=f"Closed attendance session #{session.id} for {session.subject.code}",
        actor=actor,
        related_object_type="AttendanceSession",
        related_object_id=session.id,
        details={"subject_code": session.subject.code},
        request=request,
    )
    return session


def cancel_attendance_session(
    session: AttendanceSession,
    *,
    actor,
    request=None,
) -> AttendanceSession:
    if not (actor.is_admin_role or (actor.is_faculty_role and session.faculty.user_id == actor.id)):
        raise PermissionDenied("You do not have permission to cancel this session.")
    if session.status == AttendanceSession.Status.CANCELLED:
        return session

    with transaction.atomic():
        session.status = AttendanceSession.Status.CANCELLED
        session.closed_at = session.closed_at or timezone.now()
        session.save(update_fields=["status", "closed_at", "updated_at"])

    log_audit_event(
        event_type=AuditLog.EventType.SESSION_CANCELLED,
        summary=f"Cancelled attendance session #{session.id} for {session.subject.code}",
        actor=actor,
        related_object_type="AttendanceSession",
        related_object_id=session.id,
        details={"subject_code": session.subject.code},
        request=request,
    )
    return session


def _resolve_session_by_public_id(session_public_id: str) -> AttendanceSession | None:
    try:
        parsed_uuid = uuid.UUID(str(session_public_id).strip())
    except (ValueError, TypeError, AttributeError):
        return None
    return (
        AttendanceSession.objects.select_related("subject", "subject__classroom", "faculty__user")
        .filter(public_id=parsed_uuid)
        .first()
    )


def preview_qr_scan(
    *,
    user: User,
    session_public_id: str,
    submitted_token: str,
) -> AttendanceSubmissionResult:
    """
    Read-only server validation before showing the student's confirmation card.
    Does not create an AttendanceRecord (actual submission must happen via CSRF-protected POST).
    """
    if not user.is_authenticated:
        return AttendanceSubmissionResult(
            accepted=False,
            code="UNAUTHENTICATED",
            message="Please sign in as a student to submit attendance.",
        )
    if not user.is_active:
        return AttendanceSubmissionResult(
            accepted=False,
            code="INACTIVE_ACCOUNT",
            message="Your account is inactive. Please contact an administrator.",
        )
    if user.role != User.Role.STUDENT or not hasattr(user, "student_profile"):
        return AttendanceSubmissionResult(
            accepted=False,
            code="WRONG_ROLE",
            message="Only student accounts with an active student profile can mark QR attendance.",
        )

    session = _resolve_session_by_public_id(session_public_id)
    if session is None:
        return AttendanceSubmissionResult(
            accepted=False,
            code="INVALID_SESSION",
            message="The scanned attendance session was not found or the QR link is malformed.",
        )

    now = timezone.now()
    if session.status != AttendanceSession.Status.OPEN:
        return AttendanceSubmissionResult(
            accepted=False,
            code="SESSION_CLOSED",
            message=f"This attendance session is {session.get_status_display().lower()} and no longer accepts scans.",
            session=session,
        )
    if session.is_before_start(now):
        return AttendanceSubmissionResult(
            accepted=False,
            code="NOT_STARTED",
            message="This attendance session has not started yet.",
            session=session,
        )
    if session.is_expired(now):
        return AttendanceSubmissionResult(
            accepted=False,
            code="SESSION_EXPIRED",
            message="This attendance session has expired.",
            session=session,
        )

    if not submitted_token or not hmac.compare_digest(hash_token(submitted_token.strip()), session.token_hash):
        return AttendanceSubmissionResult(
            accepted=False,
            code="INVALID_TOKEN",
            message="This QR token is invalid or has rotated. Please scan the latest QR code displayed by your faculty.",
            session=session,
        )

    student_profile = user.student_profile
    enrolled = StudentEnrolment.objects.filter(
        student=student_profile,
        subject=session.subject,
        is_active=True,
    ).exists()
    if not enrolled:
        return AttendanceSubmissionResult(
            accepted=False,
            code="NOT_ENROLLED",
            message="You are not actively enrolled in this subject.",
            session=session,
        )

    existing = AttendanceRecord.objects.filter(session=session, student=student_profile).first()
    if existing is not None:
        return AttendanceSubmissionResult(
            accepted=False,
            code="ALREADY_RECORDED",
            message=f"Your attendance for this session is already recorded as {existing.get_status_display()}.",
            record=existing,
            session=session,
        )

    return AttendanceSubmissionResult(
        accepted=True,
        code="READY",
        message="Session verified. Confirm below to submit your attendance.",
        session=session,
    )


def submit_qr_attendance(
    *,
    user: User,
    session_public_id: str,
    submitted_token: str,
    request=None,
) -> AttendanceSubmissionResult:
    """
    Authoritative server-side validation and atomic attendance creation.
    Enforces authentication, role, session state, expiry window, token hash,
    active enrolment, duplicate checks, rate limiting, and DB uniqueness constraint.
    """
    rl_identifier = f"user:{user.id}" if getattr(user, "is_authenticated", False) else "anon"
    limited, _ = is_rate_limited("attendance_submit", rl_identifier)
    if limited:
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_RATE_LIMITED,
            summary="Rate limit exceeded on attendance submission",
            actor=user if getattr(user, "is_authenticated", False) else None,
            related_object_type="AttendanceSession",
            related_object_id=str(session_public_id)[:64],
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="RATE_LIMITED",
            message="Too many attendance attempts. Please wait a moment and try again.",
        )

    if not getattr(user, "is_authenticated", False):
        return AttendanceSubmissionResult(
            accepted=False,
            code="UNAUTHENTICATED",
            message="Authentication is required to submit attendance.",
        )

    if not user.is_active:
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_INACTIVE,
            summary="Inactive user attempted attendance submission",
            actor=user,
            related_object_type="User",
            related_object_id=user.id,
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="INACTIVE_ACCOUNT",
            message="Your account is inactive.",
        )

    if user.role != User.Role.STUDENT or not hasattr(user, "student_profile"):
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_WRONG_ROLE,
            summary=f"Non-student role ({user.role}) attempted attendance submission",
            actor=user,
            related_object_type="User",
            related_object_id=user.id,
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="WRONG_ROLE",
            message="Only student accounts can submit QR attendance.",
        )

    session = _resolve_session_by_public_id(session_public_id)
    if session is None:
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_INVALID_TOKEN,
            summary="Attendance rejected: invalid or unknown session reference",
            actor=user,
            related_object_type="AttendanceSession",
            related_object_id="",
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="INVALID_SESSION",
            message="Invalid attendance session reference.",
        )

    if session.status != AttendanceSession.Status.OPEN:
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_CLOSED,
            summary=f"Attendance rejected: session #{session.id} is {session.status}",
            actor=user,
            related_object_type="AttendanceSession",
            related_object_id=session.id,
            details={"subject_code": session.subject.code, "session_status": session.status},
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="SESSION_CLOSED",
            message="This attendance session is closed and no longer accepts submissions.",
            session=session,
        )

    now = timezone.now()
    if session.is_before_start(now):
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_NOT_STARTED,
            summary=f"Attendance rejected: session #{session.id} has not started yet",
            actor=user,
            related_object_type="AttendanceSession",
            related_object_id=session.id,
            details={"subject_code": session.subject.code},
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="NOT_STARTED",
            message="This attendance session has not started yet.",
            session=session,
        )

    if session.is_expired(now):
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_EXPIRED,
            summary=f"Attendance rejected: session #{session.id} has expired",
            actor=user,
            related_object_type="AttendanceSession",
            related_object_id=session.id,
            details={"subject_code": session.subject.code},
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="SESSION_EXPIRED",
            message="This attendance session has expired.",
            session=session,
        )

    clean_token = (submitted_token or "").strip()
    if not clean_token or not hmac.compare_digest(hash_token(clean_token), session.token_hash):
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_INVALID_TOKEN,
            summary=f"Attendance rejected: invalid or rotated QR token for session #{session.id}",
            actor=user,
            related_object_type="AttendanceSession",
            related_object_id=session.id,
            details={"subject_code": session.subject.code},
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="INVALID_TOKEN",
            message="Invalid or rotated QR token. Please scan the current QR code.",
            session=session,
        )

    student_profile = user.student_profile
    enrolled = StudentEnrolment.objects.filter(
        student=student_profile,
        subject=session.subject,
        is_active=True,
    ).exists()
    if not enrolled:
        log_audit_event(
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_NOT_ENROLLED,
            summary=f"Attendance rejected: {student_profile.student_number} not enrolled in {session.subject.code}",
            actor=user,
            related_object_type="AttendanceSession",
            related_object_id=session.id,
            details={"subject_code": session.subject.code, "student_number": student_profile.student_number},
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="NOT_ENROLLED",
            message="You are not actively enrolled in this subject.",
            session=session,
        )

    existing = AttendanceRecord.objects.filter(session=session, student=student_profile).first()
    if existing is not None:
        log_audit_event( 
            event_type=AuditLog.EventType.ATTENDANCE_REJECTED_DUPLICATE,
            summary=f"Duplicate attendance rejected for {student_profile.student_number} in session #{session.id}",
            actor=user,
            related_object_type="AttendanceSession",
            related_object_id=session.id,
            details={"subject_code": session.subject.code, "student_number": student_profile.student_number},
            request=request,
        )
        return AttendanceSubmissionResult(
            accepted=False,
            code="ALREADY_RECORDED",
            message="Your attendance has already been recorded for this session.",
            record=existing,
            session=session,
        )

    record = None
    for attempt in range(4):
        try:
            with transaction.atomic():
                record = AttendanceRecord.objects.create(
                    session=session,
                    student=student_profile,
                    status=AttendanceRecord.Status.PRESENT,
                    source=AttendanceRecord.Source.QR,
                    marked_at=now,
                )
            break
        except IntegrityError:
            existing_after_race = AttendanceRecord.objects.filter(
                session=session, student=student_profile
            ).first()
            log_audit_event(
                event_type=AuditLog.EventType.ATTENDANCE_REJECTED_DUPLICATE,
                summary=f"Concurrent duplicate attendance prevented for {student_profile.student_number} in session #{session.id}",
                actor=user,
                related_object_type="AttendanceSession",
                related_object_id=session.id,
                details={"subject_code": session.subject.code, "student_number": student_profile.student_number},
                request=request,
            )
            return AttendanceSubmissionResult(
                accepted=False,
                code="ALREADY_RECORDED",
                message="Your attendance has already been recorded for this session.",
                record=existing_after_race,
                session=session,
            )
        except OperationalError:
            existing_after_lock = AttendanceRecord.objects.filter(
                session=session, student=student_profile
            ).first()
            if existing_after_lock is not None:
                log_audit_event(
                    event_type=AuditLog.EventType.ATTENDANCE_REJECTED_DUPLICATE,
                    summary=f"Concurrent duplicate attendance prevented for {student_profile.student_number} in session #{session.id}",
                    actor=user,
                    related_object_type="AttendanceSession",
                    related_object_id=session.id,
                    details={"subject_code": session.subject.code, "student_number": student_profile.student_number},
                    request=request,
                )
                return AttendanceSubmissionResult(
                    accepted=False,
                    code="ALREADY_RECORDED",
                    message="Your attendance has already been recorded for this session.",
                    record=existing_after_lock,
                    session=session,
                )
            if attempt == 3:
                raise
            import time

            time.sleep(0.05 * (attempt + 1))

    log_audit_event(
        event_type=AuditLog.EventType.ATTENDANCE_ACCEPTED,
        summary=f"Attendance recorded for {student_profile.student_number} in {session.subject.code}",
        actor=user,
        related_object_type="AttendanceRecord",
        related_object_id=record.id,
        details={
            "session_id": session.id,
            "subject_code": session.subject.code,
            "student_number": student_profile.student_number,
        },
        request=request,
    )
    return AttendanceSubmissionResult(
        accepted=True,
        code="ACCEPTED",
        message=f"Attendance recorded successfully for {session.subject.code} ({session.subject.name}).",
        record=record,
        session=session,
    )


def correct_attendance_record(
    *,
    session: AttendanceSession,
    student: StudentProfile,
    new_status: str,
    reason: str,
    actor: User,
    request=None,
) -> AttendanceRecord:
    """
    Correct or manually record a student's attendance for a session.
    Requires faculty assignment to the session subject (or admin) and a non-empty reason.
    """
    if not actor.is_active:
        raise PermissionDenied("Inactive users cannot correct attendance.")

    is_permitted_faculty = (
        actor.is_faculty_role
        and hasattr(actor, "faculty_profile")
        and (
            session.faculty_id == actor.faculty_profile.id
            or faculty_is_assigned_to_subject(actor.faculty_profile, session.subject)
        )
    )
    if not (actor.is_admin_role or is_permitted_faculty):
        raise PermissionDenied("You do not have permission to correct attendance for this session.")

    clean_reason = (reason or "").strip()
    if not clean_reason:
        raise ValidationError("A non-empty reason is required to record an attendance correction.")

    if new_status not in AttendanceRecord.Status.values:
        raise ValidationError("Invalid attendance status selected.")

    has_existing = AttendanceRecord.objects.filter(session=session, student=student).exists()
    is_enrolled = StudentEnrolment.objects.filter(student=student, subject=session.subject).exists()
    if not has_existing and not is_enrolled:
        raise ValidationError("Selected student is not enrolled in this subject.")

    with transaction.atomic():
        record = AttendanceRecord.objects.select_for_update().filter(
            session=session,
            student=student,
        ).first()
        before_status = record.status if record else "NONE"
        if record is None:
            record = AttendanceRecord.objects.create(
                session=session,
                student=student,
                status=new_status,
                source=AttendanceRecord.Source.MANUAL_CORRECTION,
                marked_at=timezone.now(),
                last_corrected_by=actor,
                last_correction_reason=clean_reason,
            )
        else:
            record.status = new_status
            record.source = AttendanceRecord.Source.MANUAL_CORRECTION
            record.last_corrected_by = actor
            record.last_correction_reason = clean_reason
            record.save(
                update_fields=[
                    "status",
                    "source",
                    "last_corrected_by",
                    "last_correction_reason",
                    "updated_at",
                ]
            )

    log_audit_event(
        event_type=AuditLog.EventType.ATTENDANCE_CORRECTED,
        summary=(
            f"Corrected attendance for {student.student_number} in {session.subject.code} "
            f"({before_status} -> {new_status})"
        ),
        actor=actor,
        related_object_type="AttendanceRecord",
        related_object_id=record.id,
        details={
            "session_id": session.id,
            "subject_code": session.subject.code,
            "student_number": student.student_number,
            "before_status": before_status,
            "after_status": new_status,
            "reason": clean_reason,
        },
        request=request,
    )
    return record


def calculate_student_subject_stats(
    *,
    student: StudentProfile,
    subject: Subject,
    date_from=None,
    date_to=None,
    threshold_percent: float | Decimal | None = None,
    now=None,
) -> dict:
    """
    Centralised attendance percentage calculation:
      completed_sessions = non-cancelled sessions for `subject` that have started and either
                           have closed/expired OR already contain an attendance record for `student`.
      percentage = present_count / (completed_count - excused_count) * 100
      Excused sessions are excluded from the denominator so approved excused absences
      neither inflate present count nor penalise the student's percentage.
      Returns 0.0 when effective denominator is 0 to prevent division-by-zero errors.
    """
    now = now or timezone.now()
    if threshold_percent is None:
        threshold_percent = float(SystemSetting.get_solo().low_attendance_threshold_percent)
    else:
        threshold_percent = float(threshold_percent)

    sessions_qs = (
        AttendanceSession.objects.filter(subject=subject, start_time__lte=now)
        .exclude(status=AttendanceSession.Status.CANCELLED)
        .filter(
            Q(status=AttendanceSession.Status.CLOSED)
            | Q(expiry_time__lte=now)
            | Q(records__student=student)
        )
        .distinct()
    )
    if date_from is not None:
        sessions_qs = sessions_qs.filter(start_time__date__gte=date_from)
    if date_to is not None:
        sessions_qs = sessions_qs.filter(start_time__date__lte=date_to)

    session_ids = list(sessions_qs.values_list("id", flat=True))
    completed_count = len(session_ids)

    records = AttendanceRecord.objects.filter(
        student=student,
        session_id__in=session_ids,
    )
    present_count = records.filter(status=AttendanceRecord.Status.PRESENT).count()
    excused_count = records.filter(status=AttendanceRecord.Status.EXCUSED).count()
    explicit_absent_count = records.filter(status=AttendanceRecord.Status.ABSENT).count()
    unmarked_absent_count = max(completed_count - (present_count + excused_count + explicit_absent_count), 0)
    absent_count = explicit_absent_count + unmarked_absent_count

    effective_total = max(completed_count - excused_count, 0)
    percentage = round((present_count / effective_total) * 100, 2) if effective_total > 0 else 0.0
    is_low = effective_total > 0 and percentage < threshold_percent

    return {
        "subject": subject,
        "completed_sessions": completed_count,
        "present_count": present_count,
        "absent_count": absent_count,
        "excused_count": excused_count,
        "effective_total": effective_total,
        "percentage": percentage,
        "is_low": is_low,
        "threshold_percent": threshold_percent,
    }
