# POLAR DESK — Final-Year Project Blueprint

## 1. Problem statement

Digital Platform for Efficient Remote Management of Indian Antarctic Research Stations.

Indian Antarctic research infrastructure operates in remote environments, where fragmented operational records and intermittent connectivity can complicate centralized oversight. Polar Desk provides one web-based prototype for tracking station resources, equipment service, research progress, weather observations, personnel and operational incidents.

## 2. Objectives

1. Provide an authenticated and role-based operational dashboard.
2. Maintain separate Bharati and Maitri station records and personnel assignments.
3. Keep an auditable inventory and generate alerts from stock thresholds.
4. Manage equipment and repairs through a controlled ticket lifecycle.
5. Store research projects, scientist assignments, and progress notes.
6. Organize weather observation history while distinguishing simulated and manually entered data.
7. Track incident acknowledgement and resolution.
8. Generate simple analytics and downloadable records.

## 3. User actors

| Actor | Scope | Responsibilities |
|---|---|---|
| Central Administrator | All stations | Accounts, oversight, reports, station editing |
| Station Manager | Assigned station | Inventory, equipment, ticket approvals, incidents, research, manual weather |
| Scientist | Assigned station | Own assigned research projects, progress notes, view inventory/weather, report incidents |
| Technician | Assigned station | Report faults, see assigned/reported tickets, advance assigned tasks, report incidents |

The backend enforces station isolation on every record-level operation. Buttons hidden in the UI do not substitute for backend authorization.

## 4. System layout

```mermaid
flowchart TD
    A[Browser and responsive Django templates] --> B[Django views and role permissions]
    B --> C[Services: inventory transactions and alert generation]
    B --> D[Django ORM]
    C --> D
    D --> E[(SQLite database)]
    B --> F[CSV export and HTML dashboards]
    G[Manual input and demo weather records] --> B
```

## 5. Core entities

- Station → has many Profile, InventoryItem, Equipment, ResearchProject, WeatherReading, Incident, Alert.
- User → has one Profile and can report tickets/incidents, own projects, record stock transactions.
- InventoryItem → has many StockTransaction entries.
- Equipment → has many MaintenanceTicket entries.
- ResearchProject → has many ResearchUpdate entries.
- Notification → belongs to a User.
- AuditLog → stores important action summaries.

```mermaid
erDiagram
    STATION ||--o{ PROFILE : assigns
    STATION ||--o{ INVENTORY_ITEM : supplies
    STATION ||--o{ EQUIPMENT : operates
    STATION ||--o{ RESEARCH_PROJECT : supports
    STATION ||--o{ WEATHER_READING : records
    STATION ||--o{ INCIDENT : reports
    INVENTORY_ITEM ||--o{ STOCK_TRANSACTION : has
    EQUIPMENT ||--o{ MAINTENANCE_TICKET : has
    RESEARCH_PROJECT ||--o{ RESEARCH_UPDATE : tracks
    USER ||--|| PROFILE : owns
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ AUDIT_LOG : generates
```

## 6. Typical pages

- Login / dashboard / account profile / notifications
- Station cards and detail pages, admin station editing
- Personnel list, admin account creation
- Inventory table, item editor, stock receipt/consumption page, stock history
- Equipment register, equipment editor and asset details
- Maintenance ticket list, fault report and stateful ticket actions
- Research project list, new project, details and progress entry
- Weather snapshot, station selector, history and manual observation form
- Incident list, incident entry, incident detail and resolution forms
- Operational analytics, fuel endurance and CSV exports

## 7. Essential business logic

### Inventory transaction
- Only central admins and assigned-station managers may change stock.
- Transactions are committed in a database transaction.
- Negative quantity and overconsumption are rejected.
- Stock history records item, action, amount, new balance, actor and time.
- At/below minimum threshold raises a deduplicated alert.
- Replenishing above threshold deactivates that alert.

### Maintenance lifecycle
- Open → Assigned → In Progress → Ready for Verification → Closed.
- Managers assign active technicians from their own station.
- Assigned technicians can start work and send it to review.
- Managers must provide resolution notes for closure.
- Invalid transitions return a permission error.

### Research
- Managers create projects and assign lead scientists from the same station.
- A scientist can view and update only projects where that scientist is lead.
- Progress is entered as 0 to 100% with dated notes.

### Incident
- Any authenticated station role can report an incident at an authorized station.
- High/critical reports generate active station alerts and management notifications.
- Management can acknowledge and resolve; closure requires notes.

## 8. Functional / nonfunctional requirements

**Functional:** authentication, station visibility, inventory, equipment, maintenance, research, weather data, incidents, notifications, audit trail, reports.

**Nonfunctional:** understandable responsive UI, input validation, auditability, secure sessions, server-side role isolation, consistent database updates, distinct source labeling, automated tests, portability to Python + SQLite, no reliance on external APIs.

## 9. Demonstration sequence

1. Sign in as `manager_bharati`.
2. Open Bharati inventory and record diesel consumption sufficient to cross the minimum threshold.
3. Confirm the active warning appears.
4. Sign out and sign in as `admin`; observe the alert in the consolidated dashboard.
5. Open analytics and explain the historic-consumption fuel estimate.
6. Sign in as `tech_bharati`, open the assigned generator ticket, start and submit work for verification.
7. Sign in as `manager_bharati` and close the ticket with resolution notes.
8. Sign in as `scientist_bharati` and record a research progress update.
9. Show incident management, weather history, permissions, and CSV export.

## 10. Current scope limitations and possible future upgrades

- Uses fictional initial operational records and simulated weather data.
- Does not integrate physical equipment or actual station network links.
- Does not provide offline synchronization (a possible advanced future phase).
- Does not offer live emergency dispatch or critical station safety monitoring.
- No satellite, government, or private operational API connection.
- Public deployment requires production-grade security and infrastructure work.

## 11. Proposed evaluation categories

Functionality, correct permission enforcement, responsive UI, auditable inventory, workflow completeness, analytical clarity, test coverage, documentation and live demonstration.
