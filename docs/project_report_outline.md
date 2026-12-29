# Project Documentation Outline
## QR-Based Smart Attendance Management System: A Web Application with Layered Anti-Cheating Security

- **Candidate:** Ritesh Sharma
- **Course:** BCA Third Year
- **Academic Year:** 2026–2027
- **Roll / Enrolment Number:** `[PLACEHOLDER: Roll / Enrolment Number]`
- **Project Guide:** `[PLACEHOLDER: Project Guide Name]`
- **Institution:** `[PLACEHOLDER: College Name]`
- **Affiliated University:** `[PLACEHOLDER: University Name]`

---

### 1. Introduction
Overview of classroom attendance challenges, proxy attendance risks, and the role of server-validated dynamic QR codes in modernising academic record-keeping.

### 2. Objectives
- Replace error-prone paper attendance registers with a browser-accessible, mobile-friendly QR workflow.
- Enforce layered security: authentication, role-based access control, active subject enrolment checks, short expiry windows, configurable QR rotation, rate limiting, and database-level duplicate prevention.
- Provide transparent audit trails for all accepted, rejected, and manually corrected attendance entries.
- Centralise attendance percentage calculations and enable authorised, formula-safe CSV reporting.

### 3. Problem Definition
Manual roll calls consume lecture time and delay consolidated reporting, whereas naive static QR forms allow students to share links across devices, submit after class ends, or submit duplicate entries.

### 4. Scope
- **In Scope (Implemented v1.0):** Administrator user/academic management, Faculty QR session lifecycle and mandatory-reason corrections, Student in-app/native QR scanning and personal attendance history, Audit Logs, Filterable Reports, and CSV Export.
- **Out of Scope (v1.0):** Biometric/facial recognition, GPS-as-proof-of-presence, native iOS/Android binaries, and live institutional ERP/SSO integrations.

### 5. Existing System vs. Proposed System
- **Existing System:** Paper registers or generic survey forms lacking enrolment verification, token rotation, concurrent duplicate guards, or audit logs.
- **Proposed System:** Modular Django architecture (`Browser -> Django View -> Service Layer -> Relational DB`) enforcing every rule on the server.

### 6. System Requirements
- **Functional Requirements:** Role-specific dashboards, academic hierarchy (`AcademicYear -> Semester -> Classroom -> Subject`), `FacultyAssignment`, `StudentEnrolment`, `AttendanceSession`, `AttendanceRecord`, `AuditLog`.
- **Non-Functional Requirements:** CSRF protection, PBKDF2/Django password hashing, environment-driven secrets, HTTPS/cookie hardening in production, rate limiting, data minimisation.

### 7. System Design
Reference `docs/diagrams.md` for:
- System Architecture Diagram
- Use-Case Diagram
- Entity-Relationship (ER) Diagram
- Class Diagram
- QR Attendance Sequence Diagram
- Attendance Activity / Swimlane Diagram
- Project Schedule / Gantt Chart

### 8. Methodology
Incremental 7-phase engineering methodology following a clean separation of concerns between Django views, domain services (`attendance/services.py`, `audit/services.py`), and database constraints.

### 9. Testing & Verification
Summary of automated Django `TestCase` and `TransactionTestCase` suites covering `TC-01` through `TC-10`, concurrency race prevention, token rotation, percentage math, inactive accounts, and CSV injection escaping (`docs/traceability_matrix.md`).

### 10. Advantages
- Eliminates manual tallying and provides live session totals.
- Prevents duplicate records even under concurrent requests.
- Enforces accountability via mandatory correction reasons and immutable audit logs.

### 11. Limitations
- Requires active network connectivity for real-time QR submission (mitigated via documented manual fallback).
- A QR scan verifies token possession by an authenticated enrolled account, not physical classroom presence; classroom supervision remains essential.
- In-app browser camera scanning requires HTTPS or `localhost`.

### 12. Future Enhancements
PWA offline shell, multilingual UI, institutional SSO (SAML/OIDC), approved ERP/LMS API integration, SMTP email alerts, scheduled reports, and automated PostgreSQL backup pipelines.

### 13. Conclusion
Summary of how layered server-side validation, database integrity, and clean auditability deliver a dependable academic attendance platform.

### 14. References
- Django Software Foundation. *Django Documentation (v5.2 LTS)*. https://docs.djangoproject.com/
- OWASP Foundation. *Cross-Site Request Forgery (CSRF) & CSV Injection Prevention Cheat Sheets*. https://cheatsheetseries.owasp.org/
- Bootstrap Team. *Bootstrap 5.3 Documentation*. https://getbootstrap.com/
- `qrcode` Python Library & `html5-qrcode` JavaScript Library documentation.
