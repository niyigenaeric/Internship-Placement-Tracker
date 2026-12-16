import { useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import { ApiError, apiFetch, legacyAppUrl } from "./api";

type User = {
  id: number;
  name: string;
  email: string;
  role: string;
  student: {
    id: number;
    verification_status: string;
  } | null;
};

type Page =
  | "home"
  | "opportunities"
  | "applications"
  | "placements"
  | "reports"
  | "settings";

type Student = {
  id: number;
  school: string;
  student_number: string | null;
  program: string;
  cohort: string;
  system_code: string | null;
  verification_status: string;
  verification_status_label: string;
};

type Notification = {
  id: number;
  title: string;
  body: string;
  read_at: string | null;
  created_at: string;
};

type Opportunity = {
  id: number;
  title: string;
  description: string;
  location: string;
  slots: number;
  closes_at: string | null;
  organization: { id: number; name: string; industry: string };
  applied: boolean;
};

type InternshipRequest = {
  id: number;
  organization: { id: number; name: string };
  message: string;
  status: string;
  status_label: string;
  response: string;
  invited_opportunity: { id: number; title: string } | null;
  created_at: string;
};

type Application = {
  id: number;
  status: string;
  status_label: string;
  cover_letter: string;
  acceptance_letter: string;
  rejection_reason: string;
  applied_at: string;
  opportunity: { id: number; title: string; organization: string };
  documents: {
    cover_letter: string | null;
    recommendation_letter: string | null;
    decision_letter: string | null;
  };
  status_history: {
    status_label: string;
    note: string;
    created_at: string;
  }[];
};

type Placement = {
  id: number;
  status_label: string;
  start_date: string | null;
  end_date: string | null;
  opportunity: { title: string; organization: string };
};

type ProgressReport = {
  id: number;
  title: string;
  content: string;
  period_start: string | null;
  period_end: string | null;
  status_label: string;
  submitted_at: string;
  placement: { id: number; opportunity: string };
};

type DashboardData = {
  student: Student;
  summary: {
    open_opportunities: number;
    applications: number;
    pending_applications: number;
    placements: number;
    reports: number;
    unread_notifications: number;
  };
  notifications: Notification[];
  opportunities: Opportunity[];
  applications: {
    id: number;
    status_label: string;
    applied_at: string;
    opportunity: string;
    organization: string;
  }[];
  placements: Placement[];
};

type OpportunitiesData = {
  opportunities: Opportunity[];
  organizations: { id: number; name: string; industry: string }[];
  requests_remaining: number;
  requests: InternshipRequest[];
};

type OpportunityDetail = {
  opportunity: Opportunity;
  application: Application | null;
  questions: {
    id: number;
    question: string;
    answer: string;
    asked_at: string;
  }[];
};

type SettingsData = {
  student: Pick<
    Student,
    | "school"
    | "student_number"
    | "program"
    | "cohort"
    | "verification_status"
    | "verification_status_label"
  >;
  documents: {
    id: number;
    filename: string;
    created_at: string;
    download_url: string;
  }[];
};

type StudentPortalProps = {
  user: User;
  onSignOut: () => void;
  onSessionExpired: () => void;
};

const navigation: { page: Page; label: string }[] = [
  { page: "home", label: "Home" },
  { page: "opportunities", label: "Internships" },
  { page: "applications", label: "Applications" },
  { page: "placements", label: "Placements" },
  { page: "reports", label: "Progress reports" },
  { page: "settings", label: "Settings" },
];

function displayDate(value: string | null): string {
  if (!value) return "Not specified";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(
    new Date(value),
  );
}

function PortalCard({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="portal-section">
      <h2>{title}</h2>
      {children}
    </section>
  );
}

export default function StudentPortal({
  user,
  onSignOut,
  onSessionExpired,
}: StudentPortalProps) {
  const [page, setPage] = useState<Page>("home");
  const [selectedOpportunityId, setSelectedOpportunityId] = useState<number | null>(
    null,
  );
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [opportunitiesData, setOpportunitiesData] =
    useState<OpportunitiesData | null>(null);
  const [opportunityDetail, setOpportunityDetail] =
    useState<OpportunityDetail | null>(null);
  const [applications, setApplications] = useState<Application[]>([]);
  const [placements, setPlacements] = useState<Placement[]>([]);
  const [reports, setReports] = useState<ProgressReport[]>([]);
  const [activePlacements, setActivePlacements] = useState<
    { id: number; opportunity: string }[]
  >([]);
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  const verified =
    user.student?.verification_status === "verified";

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");

    async function loadPage() {
      try {
        if (page === "home") {
          setDashboard(await apiFetch<DashboardData>("/api/student/dashboard/"));
        } else if (page === "opportunities" && selectedOpportunityId) {
          setOpportunityDetail(
            await apiFetch<OpportunityDetail>(
              `/api/student/opportunities/${selectedOpportunityId}/`,
            ),
          );
        } else if (page === "opportunities") {
          setOpportunitiesData(
            await apiFetch<OpportunitiesData>("/api/student/opportunities/"),
          );
          setOpportunityDetail(null);
        } else if (page === "applications") {
          const result = await apiFetch<{ applications: Application[] }>(
            "/api/student/applications/",
          );
          setApplications(result.applications);
        } else if (page === "placements") {
          const result = await apiFetch<{
            placements: Placement[];
            reports: ProgressReport[];
          }>("/api/student/placements/");
          setPlacements(result.placements);
          setReports(result.reports);
        } else if (page === "reports") {
          const result = await apiFetch<{
            reports: ProgressReport[];
            active_placements: { id: number; opportunity: string }[];
          }>("/api/student/reports/");
          setReports(result.reports);
          setActivePlacements(result.active_placements);
        } else if (page === "settings") {
          setSettings(await apiFetch<SettingsData>("/api/student/settings/"));
        }
      } catch (reason) {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) {
          onSessionExpired();
        } else if (active) {
          setError(reason instanceof Error ? reason.message : "Could not load this page.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadPage();
    return () => {
      active = false;
    };
  }, [page, reloadKey, selectedOpportunityId, onSessionExpired]);

  const filteredOpportunities = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return opportunitiesData?.opportunities ?? [];
    return (opportunitiesData?.opportunities ?? []).filter((item) =>
      [
        item.title,
        item.organization.name,
        item.organization.industry,
        item.location,
      ]
        .join(" ")
        .toLowerCase()
        .includes(query),
    );
  }, [opportunitiesData, search]);

  async function mutate(
    action: () => Promise<unknown>,
    successMessage: string,
  ): Promise<boolean> {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(successMessage);
      setReloadKey((value) => value + 1);
      return true;
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        onSessionExpired();
      } else {
        setError(reason instanceof Error ? reason.message : "The action failed.");
      }
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function markNotificationRead(notificationId: number) {
    await mutate(
      () =>
        apiFetch(
          `/api/student/notifications/${notificationId}/read/`,
          { method: "POST" },
        ),
      "Notification marked as read.",
    );
  }

  function openPage(nextPage: Page) {
    setPage(nextPage);
    setSelectedOpportunityId(null);
    setNotice("");
  }

  function renderHome() {
    if (!dashboard) return null;
    const summaryCards = [
      ["Open internships", dashboard.summary.open_opportunities],
      ["Applications", dashboard.summary.applications],
      ["Placements", dashboard.summary.placements],
      ["Progress reports", dashboard.summary.reports],
    ];
    return (
      <>
        <div className="student-welcome">
          <div>
            <p className="eyebrow">Student portal</p>
            <h1>Welcome, {user.name}</h1>
            <p>Find internships and follow your placement progress.</p>
          </div>
          <span className={`verification-pill ${dashboard.student.verification_status}`}>
            {dashboard.student.verification_status_label}
          </span>
        </div>
        {!verified && (
          <div className="verification-callout" role="status">
            Your account is waiting for coordinator review. The dashboard and
            settings remain available; student features unlock after approval.
          </div>
        )}
        <div className="student-summary-grid">
          {summaryCards.map(([label, value]) => (
            <article className="student-summary-card" key={label}>
              <span>{label}</span>
              <strong>{value}</strong>
            </article>
          ))}
        </div>
        {verified && (
          <PortalCard title="Currently available internships">
            {dashboard.opportunities.length ? (
              <div className="student-list">
                {dashboard.opportunities.map((item) => (
                  <article className="student-list-card" key={item.id}>
                    <div>
                      <strong>{item.title}</strong>
                      <span>
                        {item.organization.name} · {item.location || "Location not specified"}
                      </span>
                    </div>
                    <button
                      className="text-button"
                      onClick={() => {
                        setPage("opportunities");
                        setSelectedOpportunityId(item.id);
                      }}
                    >
                      View
                    </button>
                  </article>
                ))}
              </div>
            ) : (
              <p className="empty-state">No open internships right now.</p>
            )}
            <button className="secondary-button" onClick={() => openPage("opportunities")}>
              Browse all internships
            </button>
          </PortalCard>
        )}
        <div className="student-two-column">
          <PortalCard title="Recent applications">
            {dashboard.applications.length ? (
              <div className="student-list">
                {dashboard.applications.map((item) => (
                  <article className="student-list-card" key={item.id}>
                    <div>
                      <strong>{item.opportunity}</strong>
                      <span>{item.organization} · {item.status_label}</span>
                    </div>
                    <time>{displayDate(item.applied_at)}</time>
                  </article>
                ))}
              </div>
            ) : (
              <p className="empty-state">You have not submitted any applications.</p>
            )}
            <button className="secondary-button" onClick={() => openPage("applications")}>
              View applications
            </button>
          </PortalCard>
          <PortalCard title="My student details">
            <dl className="student-details-list">
              <div><dt>School</dt><dd>{dashboard.student.school || "Not provided"}</dd></div>
              <div><dt>Student number</dt><dd>{dashboard.student.student_number || "Not provided"}</dd></div>
              <div><dt>Program</dt><dd>{dashboard.student.program || "Not provided"}</dd></div>
              <div><dt>Cohort</dt><dd>{dashboard.student.cohort || "Not provided"}</dd></div>
              {dashboard.student.system_code && (
                <div><dt>Login code</dt><dd>{dashboard.student.system_code}</dd></div>
              )}
            </dl>
            <button className="secondary-button" onClick={() => openPage("settings")}>
              Edit details
            </button>
          </PortalCard>
        </div>
        <PortalCard title={`Notifications (${dashboard.summary.unread_notifications} unread)`}>
          {dashboard.notifications.length ? (
            <div className="student-list">
              {dashboard.notifications.map((item) => (
                <article className={`notification-card${item.read_at ? "" : " unread"}`} key={item.id}>
                  <div>
                    <strong>{item.title}</strong>
                    <p>{item.body}</p>
                    <time>{displayDate(item.created_at)}</time>
                  </div>
                  {!item.read_at && (
                    <button
                      className="text-button"
                      disabled={busy}
                      onClick={() => void markNotificationRead(item.id)}
                    >
                      Mark read
                    </button>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <p className="empty-state">You do not have any notifications yet.</p>
          )}
          {dashboard.summary.unread_notifications > 0 && (
            <button
              className="secondary-button"
              disabled={busy}
              onClick={() =>
                void mutate(
                  () => apiFetch("/api/student/notifications/read-all/", { method: "POST" }),
                  "All notifications marked as read.",
                )
              }
            >
              Mark all as read
            </button>
          )}
        </PortalCard>
      </>
    );
  }

  async function submitApplication(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedOpportunityId) return;
    const formData = new FormData(event.currentTarget);
    await mutate(
      () =>
        apiFetch(
          `/api/student/opportunities/${selectedOpportunityId}/apply/`,
          { method: "POST", body: formData },
        ),
      "Application submitted.",
    );
  }

  async function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedOpportunityId) return;
    const form = event.currentTarget;
    const formData = new FormData(form);
    const ok = await mutate(
      () =>
        apiFetch(
          `/api/student/opportunities/${selectedOpportunityId}/questions/`,
          {
            method: "POST",
            body: JSON.stringify({ question: formData.get("question") }),
          },
        ),
      "Your question was sent to the recruiter.",
    );
    if (ok) form.reset();
  }

  async function submitInternshipRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    const ok = await mutate(
      () =>
        apiFetch("/api/student/internship-requests/", {
          method: "POST",
          body: JSON.stringify({
            organization: formData.get("organization"),
            message: formData.get("message"),
          }),
        }),
      "Internship request sent.",
    );
    if (ok) form.reset();
  }

  function renderOpportunities() {
    if (selectedOpportunityId) {
      const opportunity = opportunityDetail?.opportunity;
      if (!opportunity) return null;
      return (
        <PortalCard title={opportunity.title}>
          <button
            className="text-button back-button"
            onClick={() => setSelectedOpportunityId(null)}
          >
            Back to internships
          </button>
          <p className="detail-meta">
            {opportunity.organization.name}
            {opportunity.location ? ` · ${opportunity.location}` : ""}
          </p>
          <p className="detail-meta">
            {opportunity.slots} slot{opportunity.slots === 1 ? "" : "s"} · Deadline: {displayDate(opportunity.closes_at)}
          </p>
          <p className="opportunity-description">{opportunity.description}</p>
          {opportunityDetail.application ? (
            <div className="status-callout">
              Application status: <strong>{opportunityDetail.application.status_label}</strong>
            </div>
          ) : (
            <form className="student-form" onSubmit={(event) => void submitApplication(event)}>
              <h3>Apply for this internship</h3>
              <label>
                Cover letter
                <textarea name="cover_letter" rows={5} />
              </label>
              <label>
                Cover letter file (PDF, DOC, or DOCX; max 10 MB)
                <input accept=".pdf,.doc,.docx" name="cover_letter_file" type="file" />
              </label>
              <label>
                Recommendation letter (optional; max 10 MB)
                <input accept=".pdf,.doc,.docx" name="recommendation_letter" type="file" />
              </label>
              <button className="primary-button" disabled={busy} type="submit">
                Submit application
              </button>
            </form>
          )}
          <div className="question-area">
            <h3>Ask the recruiter</h3>
            <p>Questions and answers are visible to students viewing this listing. Do not include phone numbers or email addresses.</p>
            <form className="student-form" onSubmit={(event) => void submitQuestion(event)}>
              <label>
                Your question
                <textarea maxLength={2000} name="question" required rows={3} />
              </label>
              <button className="secondary-button" disabled={busy} type="submit">
                Send question
              </button>
            </form>
            <div className="student-list">
              {opportunityDetail.questions.map((question) => (
                <article className="question-card" key={question.id}>
                  <strong>Student question</strong>
                  <p>{question.question}</p>
                  {question.answer ? (
                    <p><strong>Recruiter answer:</strong> {question.answer}</p>
                  ) : (
                    <span className="muted">Waiting for the recruiter to answer.</span>
                  )}
                </article>
              ))}
            </div>
          </div>
        </PortalCard>
      );
    }
    if (!opportunitiesData) return null;
    return (
      <>
        <PortalCard title="Open internships">
          <label className="search-field">
            Search opportunities
            <input
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Title, organization, or location"
              type="search"
              value={search}
            />
          </label>
          {filteredOpportunities.length ? (
            <div className="student-list">
              {filteredOpportunities.map((item) => (
                <article className="student-list-card opportunity-card" key={item.id}>
                  <div>
                    <strong>{item.title}</strong>
                    <span>{item.organization.name} · {item.location || "Location not specified"}</span>
                    <small>Deadline: {displayDate(item.closes_at)}</small>
                  </div>
                  <button
                    className="text-button"
                    onClick={() => setSelectedOpportunityId(item.id)}
                  >
                    {item.applied ? "View application" : "View"}
                  </button>
                </article>
              ))}
            </div>
          ) : (
            <p className="empty-state">No open internships match your search.</p>
          )}
        </PortalCard>
        <PortalCard title="Request an internship">
          <p>
            You can send {opportunitiesData.requests_remaining} more request
            {opportunitiesData.requests_remaining === 1 ? "" : "s"} in the next 7 days.
          </p>
          {opportunitiesData.organizations.length ? (
            <form className="student-form" onSubmit={(event) => void submitInternshipRequest(event)}>
              <label>
                Organization
                <select name="organization" required>
                  {opportunitiesData.organizations.map((item) => (
                    <option key={item.id} value={item.id}>{item.name}</option>
                  ))}
                </select>
              </label>
              <label>
                What kind of internship are you looking for?
                <textarea maxLength={2000} name="message" required rows={4} />
              </label>
              <button
                className="primary-button"
                disabled={busy || opportunitiesData.requests_remaining === 0}
                type="submit"
              >
                Send request
              </button>
            </form>
          ) : (
            <p className="empty-state">No recruiter organizations are available yet.</p>
          )}
        </PortalCard>
        <PortalCard title="Your internship requests">
          {opportunitiesData.requests.length ? (
            <div className="student-list">
              {opportunitiesData.requests.map((item) => (
                <article className="request-card" key={item.id}>
                  <strong>{item.organization.name} · {item.status_label}</strong>
                  <p>{item.message}</p>
                  {item.response && <p>Recruiter response: {item.response}</p>}
                  {item.invited_opportunity && (
                    <button
                      className="text-button"
                      onClick={() => {
                        setPage("opportunities");
                        setSelectedOpportunityId(item.invited_opportunity!.id);
                      }}
                    >
                      View invited internship
                    </button>
                  )}
                </article>
              ))}
            </div>
          ) : (
            <p className="empty-state">You have not sent any internship requests.</p>
          )}
        </PortalCard>
      </>
    );
  }

  async function submitReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const ok = await mutate(
      () =>
        apiFetch("/api/student/reports/", {
          method: "POST",
          body: JSON.stringify({
            placement: data.get("placement"),
            title: data.get("title"),
            content: data.get("content"),
            period_start: data.get("period_start"),
            period_end: data.get("period_end"),
          }),
        }),
      "Progress report submitted.",
    );
    if (ok) form.reset();
  }

  async function submitSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    await mutate(
      () =>
        apiFetch("/api/student/settings/", {
          method: "POST",
          body: formData,
        }),
      "Student details updated. Verification status is unchanged.",
    );
  }

  function renderApplications() {
    return (
      <PortalCard title="My applications">
        {applications.length ? (
          <div className="student-list">
            {applications.map((application) => (
              <article className="application-card" key={application.id}>
                <div className="student-list-heading">
                  <div>
                    <h3>{application.opportunity.title}</h3>
                    <span>{application.opportunity.organization}</span>
                  </div>
                  <span className="application-status">{application.status_label}</span>
                </div>
                {application.cover_letter && <p>{application.cover_letter}</p>}
                {application.acceptance_letter && (
                  <div className="status-callout"><strong>Acceptance details</strong><p>{application.acceptance_letter}</p></div>
                )}
                {application.rejection_reason && (
                  <div className="status-callout rejection"><strong>Reason for rejection</strong><p>{application.rejection_reason}</p></div>
                )}
                <div className="document-links">
                  {application.documents.cover_letter && (
                    <a href={application.documents.cover_letter}>Download cover letter file</a>
                  )}
                  {application.documents.recommendation_letter && (
                    <a href={application.documents.recommendation_letter}>Download recommendation letter</a>
                  )}
                  {application.documents.decision_letter && (
                    <a href={application.documents.decision_letter}>Download signed decision letter</a>
                  )}
                </div>
                <p className="muted">Applied {displayDate(application.applied_at)}</p>
                {!!application.status_history.length && (
                  <details>
                    <summary>Status history</summary>
                    <ul>
                      {application.status_history.map((item, index) => (
                        <li key={`${item.created_at}-${index}`}>
                          {item.status_label} · {displayDate(item.created_at)}
                          {item.note ? ` — ${item.note}` : ""}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p className="empty-state">You have not applied to any internships yet.</p>
        )}
      </PortalCard>
    );
  }

  function renderPlacements() {
    return (
      <>
        <PortalCard title="My placements">
          {placements.length ? (
            <div className="student-list">
              {placements.map((placement) => (
                <article className="student-list-card" key={placement.id}>
                  <div>
                    <strong>{placement.opportunity.title}</strong>
                    <span>{placement.opportunity.organization} · {placement.status_label}</span>
                    <small>
                      {displayDate(placement.start_date)} – {displayDate(placement.end_date)}
                    </small>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <p className="empty-state">Accepted applications will appear here as placements.</p>
          )}
        </PortalCard>
        <PortalCard title="Progress reports">
          {reports.length ? (
            <div className="student-list">
              {reports.map((report) => (
                <article className="report-card" key={report.id}>
                  <div className="student-list-heading">
                    <strong>{report.title}</strong>
                    <span className="application-status">{report.status_label}</span>
                  </div>
                  <p>{report.placement.opportunity}</p>
                  <time>Submitted {displayDate(report.submitted_at)}</time>
                </article>
              ))}
            </div>
          ) : (
            <p className="empty-state">No progress reports submitted yet.</p>
          )}
          <button className="secondary-button" onClick={() => openPage("reports")}>
            Go to progress reports
          </button>
        </PortalCard>
      </>
    );
  }

  function renderReports() {
    return (
      <>
        <PortalCard title="Submit a progress report">
          {activePlacements.length ? (
            <form className="student-form" onSubmit={(event) => void submitReport(event)}>
              <label>
                Active placement
                <select name="placement" required>
                  {activePlacements.map((item) => (
                    <option key={item.id} value={item.id}>{item.opportunity}</option>
                  ))}
                </select>
              </label>
              <label>Report title<input maxLength={200} name="title" required /></label>
              <label>Progress update<textarea name="content" required rows={6} /></label>
              <div className="date-fields">
                <label>Period start<input name="period_start" type="date" /></label>
                <label>Period end<input name="period_end" type="date" /></label>
              </div>
              <button className="primary-button" disabled={busy} type="submit">
                Submit report
              </button>
            </form>
          ) : (
            <p className="empty-state">
              Reports are available after a coordinator marks one of your placements active.
            </p>
          )}
        </PortalCard>
        <PortalCard title="Submitted reports">
          {reports.length ? (
            <div className="student-list">
              {reports.map((report) => (
                <article className="report-card" key={report.id}>
                  <div className="student-list-heading">
                    <strong>{report.title}</strong>
                    <span className="application-status">{report.status_label}</span>
                  </div>
                  <p>{report.placement.opportunity}</p>
                  <p>{report.content}</p>
                  <time>Submitted {displayDate(report.submitted_at)}</time>
                </article>
              ))}
            </div>
          ) : (
            <p className="empty-state">You have not submitted any progress reports.</p>
          )}
        </PortalCard>
      </>
    );
  }

  function renderSettings() {
    if (!settings) return null;
    return (
      <>
        <PortalCard title="Student settings">
          <p className="status-callout">
            Your account status remains <strong>{settings.student.verification_status_label}</strong> after saving.
          </p>
          <p className="muted">
            A school document is optional. PDF, DOC, or DOCX files up to 10 MB are accepted.
          </p>
          <form className="student-form" onSubmit={(event) => void submitSettings(event)}>
            <label>School<input defaultValue={settings.student.school} name="school" maxLength={200} /></label>
            <label>Student number<input defaultValue={settings.student.student_number ?? ""} name="student_number" required maxLength={50} /></label>
            <label>Program / class<input defaultValue={settings.student.program} name="program" maxLength={150} /></label>
            <label>Cohort / year<input defaultValue={settings.student.cohort} name="cohort" maxLength={100} /></label>
            <label>Supporting school document<input accept=".pdf,.doc,.docx" name="supporting_document" type="file" /></label>
            <button className="primary-button" disabled={busy} type="submit">Save changes</button>
          </form>
        </PortalCard>
        <PortalCard title="School documents">
          {settings.documents.length ? (
            <ul className="document-list">
              {settings.documents.map((item) => (
                <li key={item.id}>
                  <a href={item.download_url}>{item.filename}</a>
                  <time>{displayDate(item.created_at)}</time>
                </li>
              ))}
            </ul>
          ) : (
            <p className="empty-state">No supporting documents uploaded.</p>
          )}
        </PortalCard>
      </>
    );
  }

  function renderPage() {
    if (!verified && page !== "home" && page !== "settings") {
      return (
        <div className="verification-callout" role="status">
          Student features unlock after your account is approved.
        </div>
      );
    }
    switch (page) {
      case "home":
        return renderHome();
      case "opportunities":
        return renderOpportunities();
      case "applications":
        return renderApplications();
      case "placements":
        return renderPlacements();
      case "reports":
        return renderReports();
      case "settings":
        return renderSettings();
    }
  }

  const pageTitle = navigation.find((item) => item.page === page)?.label ?? "Home";

  return (
    <main className="student-app">
      <header className="student-topbar">
        <a className="student-brand" href="/">Internship Placement Tracker</a>
        <div className="student-account">
          <span>{user.name}</span>
          <button className="quiet-button" onClick={onSignOut}>Sign out</button>
        </div>
      </header>
      <div className="student-shell">
        <nav className="student-nav" aria-label="Student portal">
          {navigation.map((item) => (
            <button
              aria-current={page === item.page ? "page" : undefined}
              className={page === item.page ? "active" : ""}
              disabled={!verified && item.page !== "home" && item.page !== "settings"}
              key={item.page}
              onClick={() => openPage(item.page)}
            >
              {item.label}
            </button>
          ))}
          <a className="legacy-link" href={legacyAppUrl}>
            Open current portal
          </a>
        </nav>
        <section className="student-content">
          <div className="student-content-heading">
            <div>
              <p className="eyebrow">Student portal</p>
              <h1>{pageTitle}</h1>
            </div>
          </div>
          {error && <p className="error" role="alert">{error}</p>}
          {notice && <p className="success-message" role="status">{notice}</p>}
          {loading ? (
            <p className="loading-message" role="status">Loading {pageTitle.toLowerCase()}...</p>
          ) : (
            renderPage()
          )}
        </section>
      </div>
    </main>
  );
}
