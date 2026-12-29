# QR-Based Smart Attendance Management System

A web-based attendance management system that uses rotating QR codes to record student attendance securely.

## 1. Project Information

- **Project Name:** QR-Based Smart Attendance Management System
- **Student:** Ritesh Sharma
- **Course:** BCA Third Year
- **Academic Year:** 2026–2027
- **Technology:** Python, Django, HTML, CSS, Bootstrap
- **Database:** SQLite

## 2. Project Overview

The QR-Based Smart Attendance Management System is a web application developed using Django.

It helps colleges and teachers manage student attendance digitally. Teachers can create attendance sessions and display QR codes. Students can scan these QR codes using their mobile phones to mark their attendance.

The system uses rotating QR codes, login authentication, student enrolment checks, and attendance validation to reduce false and duplicate attendance.

It also provides separate dashboards for administrators, faculty members, and students.

## 3. Main Features

### User Management

- Separate roles for Administrator, Faculty, and Student.
- Secure login and logout.
- Password reset functionality.
- User profile management.
- Admin can manage faculty and student accounts.
- Faculty can manage students in their assigned classes.

### Academic Management

- Manage academic years.
- Manage semesters.
- Manage classrooms.
- Manage subjects.
- Faculty can select their assigned subjects.
- Manage student enrolments.

### QR Code Attendance

- Create attendance sessions for subjects.
- Generate session-specific QR codes.
- Automatically rotate QR codes after a configured time.
- Set session duration.
- Students can scan QR codes using their mobile cameras.
- Manual QR URL entry is also available.
- Prevent duplicate attendance.
- Check student enrolment before accepting attendance.
- Faculty can view live attendance information.
- Faculty can rotate, close, or cancel sessions.
- Faculty can correct attendance with a required reason.

### Student Features

- View student dashboard.
- View enrolled subjects.
- Scan QR codes to mark attendance.
- View attendance history.
- View subject-wise attendance percentage.
- Receive approval notifications when applicable.

### Reports

- View attendance reports.
- Filter reports by date and date range.
- Filter by subject, class, and student.
- Export attendance reports as CSV files.
- Calculate attendance percentages.

### Audit Logging

- Record important system activities.
- Track attendance attempts.
- Record QR code rotations.
- Record session creation and closure.
- Track attendance corrections.
- Keep a history of important user actions.
- Avoid storing passwords and raw QR tokens in audit logs.

### System Settings

- Configure attendance session duration.
- Configure QR code rotation time.
- Set the minimum attendance percentage.
- Manage other system-level settings.

## 4. Security Features

The system uses multiple security checks to make attendance more reliable.

- Secure password hashing.
- Role-based access control.
- Time-limited QR codes.
- Rotating QR tokens.
- Server-side QR token validation.
- Student enrolment verification.
- Duplicate attendance prevention.
- Attendance session expiry checks.
- Rate limiting for attendance submissions.
- Audit logs for important activities.
- Safe CSV export to reduce spreadsheet formula risks.

**Important:** Scanning a QR code does not prove a student's physical location. QR rotation, short session durations, enrolment checks, and faculty supervision help reduce misuse.

## 5. Technology Stack

| Technology    | Purpose               |
| ------------- | --------------------- |
| Python        | Backend programming   |
| Django 5.2    | Web framework         |
| SQLite        | Local database        |
| HTML5         | Page structure        |
| CSS3          | Page styling          |
| Bootstrap 5.3 | Responsive design     |
| JavaScript    | Frontend interactions |
| qrcode        | QR code generation    |
| Pillow        | Image processing      |
| html5-qrcode  | QR code scanning      |
| WhiteNoise    | Static file serving   |

## 6. Project Structure

```text
Attendance Management System/
│
├── accounts/
├── academics/
├── attendance/
├── audit/
├── core/
├── smart_attendance/
│
├── static/
├── templates/
├── docs/
├── scripts/
│
├── manage.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 7. Installation and Setup

### Step 1: Clone the Repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd "Attendance Management System"
```

### Step 2: Create a Virtual Environment

**Windows:**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Configure Environment Variables

Create a `.env` file using `.env.example` as a reference.

Set the required environment variables for your local environment.

Keep secret keys and passwords private. Do not upload your `.env` file to GitHub.

### Step 5: Apply Database Migrations

```bash
python manage.py migrate
```

### Step 6: Create an Administrator Account

```bash
python manage.py createsuperuser
```

Follow the instructions to create your administrator account.

### Step 7: Run the Development Server

```bash
python manage.py runserver
```

Open the following address in your browser:

```text
http://127.0.0.1:8000/
```

## 8. Running Tests

Run the Django system check:

```bash
python manage.py check
```

Run the automated tests:

```bash
python manage.py test
```

## 9. Deployment

The project is developed locally using Django and SQLite.

For cloud deployment, the application requires:

- A Python-compatible hosting environment.
- Production database configuration.
- Secure environment variables.
- HTTPS support.
- Static file configuration.
- Database migrations.

PostgreSQL or MySQL can be used for production by configuring the database environment variables and installing the required database driver.

The deployment configuration may vary depending on the hosting provider.

## 10. Backup and Restore

### SQLite Backup

Before making important database changes, create a backup of `db.sqlite3`.

For example, on Windows PowerShell:

```powershell
Copy-Item db.sqlite3 db_backup.sqlite3
```

To restore, stop the server and replace the database file with the backup.

For a production database, use the backup and restore tools provided by that database system.

## 11. Future Enhancements

The following features are planned for future versions:

- Progressive Web App (PWA).
- Advanced attendance analytics.
- Automated low-attendance alerts.
- PDF report generation.
- Email notifications.
- College ERP integration.
- Single Sign-On (SSO).
- Improved multilingual support.

## 12. Project Note

This project was developed as an academic project for the BCA Third Year course.

Its main purpose is to make classroom attendance easier to manage, reduce manual work, and improve attendance record management through QR code technology.

**Project Version:** 1.0

**Project Status:** Developed locally; cloud deployment and mobile-device testing are planned.
