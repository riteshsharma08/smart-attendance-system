# System Diagrams

All diagrams below reflect the implemented codebase (`accounts`, `academics`, `attendance`, `audit`, `core`).

## 1. System Architecture Diagram

```mermaid
flowchart LR
    Browser["Browser / Mobile Camera<br/>(Bootstrap 5 + html5-qrcode)"]
    Views["Django Views & Forms<br/>(CSRF, @role_required, URL Routing)"]
    Services["Service Layer<br/>(attendance/services.py, audit/services.py,<br/>core/ratelimit.py, core/utils.py)"]
    DB["Relational Database<br/>(SQLite Dev / PostgreSQL or MySQL Prod)"]

    Browser -->|HTTP GET / CSRF POST| Views
    Views -->|Validated Input| Services
    Services -->|Atomic Transactions & Constraints| DB
    DB -->|QuerySets / IntegrityError| Services
    Services -->|Structured Results / QR PNG| Views
    Views -->|Server-Rendered HTML / JSON / CSV| Browser
```

## 2. Use-Case Diagram

```mermaid
flowchart TB
    Admin(["Administrator"])
    Faculty(["Faculty"])
    Student(["Student"])

    subgraph System["QR-Based Smart Attendance Management System"]
        UC1["Manage Users & Profiles"]
        UC2["Manage Years, Semesters, Classes, Subjects"]
        UC3["Assign Faculty & Enrol Students"]
        UC4["Configure System Settings"]
        UC5["View Read-Only Security & Audit Logs"]
        UC6["Create / Start QR Attendance Session"]
        UC7["Display & Rotate Session QR Code"]
        UC8["Close / Cancel Session & View Live Totals"]
        UC9["Correct Attendance with Mandatory Reason"]
        UC10["View Filtered Reports & Export CSV"]
        UC11["Scan QR / Open QR Link & Submit Attendance"]
        UC12["View Own Attendance History & Percentages"]
        UC13["Edit Safe Contact Profile Fields"]
    end

    Admin --> UC1
    Admin --> UC2
    Admin --> UC3
    Admin --> UC4
    Admin --> UC5
    Admin --> UC10

    Faculty --> UC6
    Faculty --> UC7
    Faculty --> UC8
    Faculty --> UC9
    Faculty --> UC10

    Student --> UC11
    Student --> UC12
    Student --> UC13
```

## 3. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    User ||--o| FacultyProfile : "has optional"
    User ||--o| StudentProfile : "has optional"
    User ||--o{ AuditLog : "performs"
    AcademicYear ||--o{ Semester : "contains"
    AcademicYear ||--o{ Classroom : "groups"
    Semester ||--o{ Classroom : "hosts"
    Classroom ||--o{ StudentProfile : "contains"
    Classroom ||--o{ Subject : "offers"
    FacultyProfile ||--o{ FacultyAssignment : "assigned via"
    Subject ||--o{ FacultyAssignment : "taught by"
    StudentProfile ||--o{ StudentEnrolment : "enrolled via"
    Subject ||--o{ StudentEnrolment : "has"
    Subject ||--o{ AttendanceSession : "tracks"
    FacultyProfile ||--o{ AttendanceSession : "conducts"
    AttendanceSession ||--o{ AttendanceRecord : "records"
    StudentProfile ||--o{ AttendanceRecord : "marked in"

    User {
        int id PK
        string username UK
        string role
        bool is_active
    }
    FacultyProfile {
        int id PK
        string faculty_code UK
        string department
    }
    StudentProfile {
        int id PK
        string student_number UK
        string roll_number
    }
    AttendanceSession {
        int id PK
        uuid public_id UK
        datetime start_time
        datetime expiry_time
        string status
        string token_hash
        string token_nonce
        int rotation_interval_seconds
    }
    AttendanceRecord {
        int id PK
        int session_id FK
        int student_id FK
        string status
        string source
        datetime marked_at
        text last_correction_reason
    }
    AuditLog {
        int id PK
        string event_type
        string related_object_type
        string related_object_id
        string summary
        json details
        datetime created_at
    }
```

## 4. Class Diagram (Core Domain Models & Services)

```mermaid
classDiagram
    class User {
        +String username
        +String role
        +Boolean is_active
        +is_admin_role() bool
        +is_faculty_role() bool
        +is_student_role() bool
    }
    class FacultyProfile {
        +String faculty_code
        +String department
    }
    class StudentProfile {
        +String student_number
        +String roll_number
    }
    class AttendanceSession {
        +UUID public_id
        +DateTime start_time
        +DateTime expiry_time
        +String status
        +String token_hash
        +String token_nonce
        +is_currently_open() bool
        +is_expired() bool
    }
    class AttendanceRecord {
        +String status
        +String source
        +DateTime marked_at
        +String last_correction_reason
    }
    class AttendanceService {
        +create_attendance_session()
        +get_or_rotate_active_token()
        +close_attendance_session()
        +submit_qr_attendance()
        +correct_attendance_record()
        +calculate_student_subject_stats()
    }

    User "1" --> "0..1" FacultyProfile
    User "1" --> "0..1" StudentProfile
    AttendanceSession "1" --> "*" AttendanceRecord
    StudentProfile "1" --> "*" AttendanceRecord
    AttendanceService ..> AttendanceSession
    AttendanceService ..> AttendanceRecord
```

## 5. QR Attendance Sequence Diagram

```mermaid
sequenceDiagram
    actor Faculty
    actor Student
    participant Browser as Student Browser
    participant View as Django View
    participant Svc as attendance/services.py
    participant DB as Database & AuditLog

    Faculty->>View: POST /attendance/sessions/create/
    View->>Svc: create_attendance_session()
    Svc->>DB: Save AttendanceSession (token_hash, nonce) + SESSION_CREATED
    Svc-->>Faculty: Display QR code (scan URL with session UUID + raw token)

    Student->>Browser: Scan QR code (camera or in-app html5-qrcode)
    Browser->>View: GET /attendance/scan/?session=...&token=...
    alt Unauthenticated
        View-->>Browser: 302 Redirect to /accounts/login/?next=/attendance/scan/...
        Student->>View: POST /accounts/login/
        View-->>Browser: Redirect back to /attendance/scan/?session=...&token=...
    end
    View->>Svc: preview_qr_scan()
    Svc-->>Browser: Render CSRF-protected confirmation form

    Student->>View: POST /attendance/submit/ (CSRF token + session + token)
    View->>Svc: submit_qr_attendance()
    Svc->>Svc: Check rate limit, active student role, window, HMAC token_hash
    Svc->>DB: Check active StudentEnrolment
    Svc->>DB: Atomic INSERT AttendanceRecord (unique session+student)
    Svc->>DB: Insert AuditLog (ATTENDANCE_ACCEPTED or REJECTED_*)
    Svc-->>View: AttendanceSubmissionResult
    View-->>Browser: Display confirmation or rejection message
```

## 6. Attendance Activity / Swimlane Diagram

```mermaid
flowchart TD
    A[Faculty opens session for assigned subject] --> B[Server generates token_hash & QR URL]
    B --> C{Rotation interval elapsed?}
    C -- Yes --> D[Server rotates nonce & invalidates old token]
    C -- No --> E[Student scans QR URL]
    D --> E
    E --> F{Authenticated as active Student?}
    F -- No --> G[Redirect to Login preserving ?next= scan URL]
    G --> F
    F -- Yes --> H{Session OPEN & within start..expiry?}
    H -- No --> I[Reject & Log Expired/Closed Audit Event]
    H -- Yes --> J{Token hash matches & Student enrolled?}
    J -- No --> K[Reject & Log Invalid/Not-Enrolled Event]
    J -- Yes --> L{Record already exists for session+student?}
    L -- Yes --> M[Reject Duplicate & Log Event]
    L -- No --> N[Atomic DB Insert PRESENT + Log Accepted]
```

## 7. Project Schedule / Gantt Chart (Academic Year 2026–2027)

```mermaid
gantt
    title QR-Based Smart Attendance Management System Schedule (2026-2027)
    dateFormat  YYYY-MM-DD
    section Phase 1-2: Foundation & Accounts
    Requirements & DB Schema Design     :done, p1, 2026-08-01, 14d
    Custom User Model & Auth Flows      :done, p2, 2026-08-15, 14d
    section Phase 3-4: Academics & QR Engine
    Academics, Assignments, Enrolments  :done, p3, 2026-09-01, 14d
    QR Generation, Rotation & Validation:done, p4, 2026-09-15, 21d
    section Phase 5-6: Dashboards & Reports
    Role Dashboards & Audit Corrections :done, p5, 2026-10-06, 14d
    Filterable Reports & Safe CSV Export:done, p6, 2026-10-20, 14d
    section Phase 7: Testing & Documentation
    Automated Security & Concurrency Tests :done, p7, 2026-11-03, 10d
    Traceability, Diagrams & Final Review  :done, p8, 2026-11-13, 7d
```
