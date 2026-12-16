# SkillNest architecture

SkillNest is a same-origin React application backed by Django REST Framework and PostgreSQL. Nginx serves the compiled React app and collected Django static files, terminates HTTPS, and proxies API and Django admin traffic to Gunicorn. Nginx reads public company images from a dedicated volume. Django reads private résumés from a separate volume and checks access before returning them.

```mermaid
flowchart LR
    Browser -->|HTTPS| Nginx
    Nginx -->|React and Django static| Static[Build and static files]
    Nginx -->|Company images| Public[(Public media)]
    Nginx -->|API and Django admin| Django[Gunicorn and Django]
    Django -->|Runtime role| PostgreSQL[(PostgreSQL)]
    Django -->|Participant-authorized PDF| Private[(Private resumes)]
    Release[Migration and collectstatic job] -->|Migration role| PostgreSQL
    Release --> Static
```

## Database relationships

The diagram covers core workflows. Django's built-in auth, groups, sessions and token-blacklist tables, and fields unrelated to the relationships are omitted. An application has a single possible conversation. A proposal also has a single possible conversation and may become a contract. Contract messages reuse the accepted proposal's conversation.

```mermaid
erDiagram
    USER ||--o| USER_PROFILE : has
    USER_PROFILE ||--o{ PROFILE_SKILL : selects
    SKILL ||--o{ PROFILE_SKILL : catalogs
    USER ||--o{ COMPANY : owns
    COMPANY ||--o{ JOB : publishes
    JOB ||--o{ JOB_SKILL : requires
    SKILL ||--o{ JOB_SKILL : catalogs
    JOB ||--o{ APPLICATION : receives
    USER ||--o{ APPLICATION : submits
    USER ||--o{ SAVED_JOB : saves
    JOB ||--o{ SAVED_JOB : referenced_by
    USER ||--o{ PROJECT : posts
    PROJECT ||--o{ PROJECT_SKILL : requires
    SKILL ||--o{ PROJECT_SKILL : catalogs
    PROJECT ||--o{ PROPOSAL : receives
    USER ||--o{ PROPOSAL : submits
    USER ||--o{ SAVED_PROJECT : saves
    PROJECT ||--o{ SAVED_PROJECT : referenced_by
    PROJECT ||--o| CONTRACT : results_in
    PROPOSAL ||--o| CONTRACT : awarded_as
    CONTRACT ||--o{ WORK_SUBMISSION : records
    CONTRACT ||--o{ REVIEW : receives
    USER ||--o{ REVIEW : writes
    USER ||--o{ REVIEW : receives
    APPLICATION o|--o| CONVERSATION : anchors
    PROPOSAL o|--o| CONVERSATION : anchors
    CONVERSATION ||--o{ MESSAGE : contains
    USER ||--o{ MESSAGE : sends
    CONVERSATION ||--o{ READ_STATE : tracks
    USER ||--o{ READ_STATE : owns
    USER ||--o{ NOTIFICATION : receives
    USER ||--o{ REPORT : files
    USER ||--o{ AUDIT_LOG : creates
```

In PostgreSQL, a conversation has exactly one of an application or a proposal. One unread cursor belongs to each participant and conversation. Notifications reference the application, proposal, contract, submission, or message that caused the event. Reports reference exactly one company, job, project, review, or message. Staff report decisions and other moderation actions produce append-only audit entries. Deletion protection keeps business records connected to their history.

## Module workflows

| Module | Flow |
| --- | --- |
| Accounts | Register a member or recruiter, sign in, edit a profile, and sign out. React keeps access tokens in memory. Browser refresh uses a rotating HttpOnly cookie and CSRF protection. |
| Companies and jobs | Recruiters create companies, publish jobs, and review applications. Members browse, save, and apply with a private PDF. Recruiters can shortlist or decide an application within the allowed transitions. |
| Freelancing | A project owner opens a listing. Another member submits a proposal. Accepting one proposal starts a contract, and the assigned member delivers work. The owner can request revisions or approve completion. Drafts, cancellations and completions can be archived and privately restored by the owner. |
| Skill matching | Match the member's unique skill IDs against a listing's unique required skill IDs. The percentage is shared required skills divided by total required skills, multiplied by 100. A listing without requirements is unscored. Recommendations apply eligibility filters and then a deterministic sort by score, recency, and ID. Profile preferences are stored for display. Matching has no ML training, prediction, or paid AI dependency. |
| Messaging and notifications | Eligible participants open application or proposal conversations. The recipient gets an in-app alert. Read positions are per participant. The client polls visible screens with a five-second delay between requests. |
| Reviews and moderation | Completed-contract participants can review one another once. Staff with model-specific permissions can resolve reports, hide or reinstate eligible content, verify companies, and manage ordinary account status. Reported message evidence is available through one audited action. |

Public directories, private endpoints, example requests, and existing Windows setup are in the [README](../README.md) and the [Postman collection](SkillNest.postman_collection.json). Staff permission requirements and remaining deployment risks are in the [security guide](security.md).
