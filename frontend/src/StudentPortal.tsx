import { useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import { ApiError, apiFetch, legacyAppUrl } from "./api";
import PortalShell, { type PortalNavigationItem } from "./PortalShell";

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

const navigation: PortalNavigationItem<Page>[] = [
  { page: "home", label: "Home", glyph: "⌂" },
  { page: "settings", label: "Student settings", glyph: "⚙" },
  { page: "opportunities", label: "Browse internships", glyph: "▰" },
  { page: "applications", label: "My applications", glyph: "✓" },
  { page: "placements", label: "My placements", glyph: "◆" },
  { page: "reports", label: "Progress reports", glyph: "▥" },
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
    <section className="activity-card portal-section">
      <div className="card-title"><h2>{title}</h2></div>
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
  const [locationFilter, setLocationFilter] = useState("");
  const [organizationFilter, setOrganizationFilter] = useState("");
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
    return (opportunitiesData?.opportunities ?? []).filter((item) =>
      (!query ||
        [
          item.title,
          item.organization.name,
          item.organization.industry,
          item.location,
        ]
          .join(" ")
          .toLowerCase()
          .includes(query)) &&
      (!locationFilter || item.location === locationFilter) &&
      (!organizationFilter || item.organization.name === organizationFilter),
    );
  }, [opportunitiesData, search, locationFilter, organizationFilter]);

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
      { label: "Open Internships", value: dashboard.summary.open_opportunities, glyph: "▰", style: "briefcase" },
      { label: "My Applications", value: dashboard.summary.applications, glyph: "✓", style: "success" },
      { label: "My Placements", value: dashboard.summary.placements, glyph: "◆", style: "trophy" },
      { label: "Progress Reports", value: dashboard.summary.reports, glyph: "▥", style: "chart" },
    ];
    return (
      <>
        <div className="welcome-row student-home-welcome">
          <div className="welcome-icon" aria-hidden="true">🎓</div>
          <div className="student-welcome-copy">
            <h1>Home</h1>
            <p>Welcome, {user.name}. Find current internships and track your progress here.</p>
          </div>
        </div>
        {!verified && (
          <section
            className={`verification-notice ${dashboard.student.verification_status === "rejected" ? "rejected-notice" : "pending-notice"}`}
            role="status"
          >
            <span className="verification-status-pill">
              Unverified · {dashboard.student.verification_status_label}
            </span>
            <div>
              <strong>
                {dashboard.student.verification_status === "rejected"
                  ? "Your student details were not approved"
                  : "Your account is awaiting verification"}
              </strong>
              <p>
                {dashboard.student.verification_status === "rejected"
                  ? "Your dashboard is available, but student features remain locked. Contact your school coordinator for help."
                  : "Your dashboard is available while a coordinator reviews your student details. Student features unlock after approval."}
              </p>
            </div>
          </section>
        )}
        <div className="summary-grid portal-summary-grid">
          {summaryCards.map(({ label, value, glyph, style }) => (
            <article className="summary-card" key={label}>
              <span className={`summary-icon ${style}`}>{glyph}</span>
              <div><small>{label}</small><strong>{value}</strong></div>
            </article>
          ))}
        </div>
        {verified && (
          <section className="activity-card available-internships-card" aria-label="Currently available internships">
            <div className="card-title">
              <h2>Currently available internships</h2>
              <span className="section-count">{dashboard.summary.open_opportunities} open</span>
              <button
                className="pipeline-link"
                onClick={() => openPage("opportunities")}
                type="button"
              >
                Browse all →
              </button>
            </div>
            <div className="opportunity-calendar-wrap">
              <table className="opportunity-calendar">
                <thead>
                  <tr>
                    <th scope="col">Closing date</th>
                    <th scope="col">Internship</th>
                    <th scope="col">Organization</th>
                    <th scope="col">Location</th>
                    <th scope="col">Slots</th>
                    <th scope="col"><span className="visually-hidden">Application</span></th>
                  </tr>
                </thead>
                <tbody>
                  {dashboard.opportunities.map((item) => (
                    <tr key={item.id}>
                      <td className="opportunity-calendar-date">
                        {item.closes_at ? displayDate(item.closes_at) : "Not specified"}
                        <small>Deadline</small>
                      </td>
                      <td className="opportunity-calendar-title">
                        <strong>{item.title}</strong>
                        <details className="calendar-description">
                          <summary>Role details</summary>
                          <p>{item.description}</p>
                        </details>
                      </td>
                      <td className="opportunity-calendar-organization">
                        <strong>{item.organization.name}</strong>
                        <small>{item.organization.industry || "Organization"}</small>
                      </td>
                      <td>{item.location || "Not specified"}</td>
                      <td className="opportunity-calendar-slots">{item.slots}</td>
                      <td className="opportunity-calendar-action">
                        {item.applied && <span className="already-applied">Applied</span>}
                        <button
                          className="portal-submit opportunity-action"
                          onClick={() => {
                            setPage("opportunities");
                            setSelectedOpportunityId(item.id);
                          }}
                          type="button"
                        >
                          View
                        </button>
                      </td>
                    </tr>
                  ))}
                  {!dashboard.opportunities.length && (
                    <tr>
                      <td className="opportunity-calendar-empty" colSpan={6}>
                        <strong>No open internships right now</strong>
                        <span>Check back later for new opportunities.</span>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}
        <div className="dashboard-bottom">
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
          <section className="student-details-card">
            <h2>My student details</h2>
            <dl className="student-details">
              <div><dt>School</dt><dd>{dashboard.student.school || "Not provided"}</dd></div>
              <div><dt>Student number</dt><dd>{dashboard.student.student_number || "Not provided"}</dd></div>
              <div><dt>Program</dt><dd>{dashboard.student.program || "Not provided"}</dd></div>
              <div><dt>Cohort</dt><dd>{dashboard.student.cohort || "Not provided"}</dd></div>
              {dashboard.student.system_code && (
                <div><dt>Login code</dt><dd>{dashboard.student.system_code}</dd></div>
              )}
            </dl>
            <button className="student-details-edit-link" onClick={() => openPage("settings")} type="button">
              Edit details
            </button>
          </section>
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
        <section className="management-card opportunity-detail-card">
          <div className="welcome-row">
            <div className="welcome-icon" aria-hidden="true">▰</div>
            <div>
              <h1>{opportunity.title}</h1>
              <p>
                {opportunity.organization.name}
                {opportunity.location ? ` · ${opportunity.location}` : ""}
              </p>
            </div>
          </div>
          <button
            className="small-action-link back-button"
            onClick={() => setSelectedOpportunityId(null)}
            type="button"
          >
            Back to internships
          </button>
          <p className="opportunity-full-description">{opportunity.description}</p>
          {opportunity.closes_at && (
            <p className="management-hint">
              Applications close {displayDate(opportunity.closes_at)}.
            </p>
          )}
          {opportunityDetail.application ? (
            <div className="application-status-panel">
              <strong>Application status: {opportunityDetail.application.status_label}</strong>
              {opportunityDetail.application.cover_letter && (
                <p>{opportunityDetail.application.cover_letter}</p>
              )}
              <div className="application-documents">
                {opportunityDetail.application.documents.cover_letter && (
                  <p>
                    <a href={opportunityDetail.application.documents.cover_letter}>
                      Download cover letter file
                    </a>
                  </p>
                )}
                {opportunityDetail.application.documents.recommendation_letter && (
                  <p>
                    <a href={opportunityDetail.application.documents.recommendation_letter}>
                      Download recommendation letter
                    </a>
                  </p>
                )}
              </div>
            </div>
          ) : (
            <>
              <h2>Apply for this internship</h2>
              <form className="management-form" onSubmit={(event) => void submitApplication(event)}>
                <div className="portal-field">
                  <label htmlFor="application-cover-letter">Cover letter</label>
                  <textarea id="application-cover-letter" name="cover_letter" rows={5} />
                </div>
                <div className="portal-field">
                  <label htmlFor="application-cover-letter-file">
                    Cover letter file (PDF, DOC, or DOCX; max 10 MB)
                  </label>
                  <input
                    accept=".pdf,.doc,.docx"
                    id="application-cover-letter-file"
                    name="cover_letter_file"
                    type="file"
                  />
                </div>
                <div className="portal-field">
                  <label htmlFor="application-recommendation-letter">
                    Recommendation letter (optional; max 10 MB)
                  </label>
                  <input
                    accept=".pdf,.doc,.docx"
                    id="application-recommendation-letter"
                    name="recommendation_letter"
                    type="file"
                  />
                </div>
                <button className="portal-submit" disabled={busy} type="submit">
                  Submit application
                </button>
              </form>
            </>
          )}
          <section className="internship-questions">
            <h3>Ask the recruiter</h3>
            <p>Questions and answers are visible to students viewing this listing. Do not include phone numbers or email addresses.</p>
            <form className="management-form" onSubmit={(event) => void submitQuestion(event)}>
              <div className="portal-field">
                <label htmlFor="student-question">Your question</label>
                <textarea id="student-question" maxLength={2000} name="question" required rows={3} />
              </div>
              <button className="small-action-link" disabled={busy} type="submit">
                Send question
              </button>
            </form>
            <h4>Questions and answers</h4>
            <div className="internship-question-list">
              {opportunityDetail.questions.map((question) => (
                <article className="internship-question" key={question.id}>
                  <p><strong>Student question</strong><br />{question.question}</p>
                  {question.answer ? (
                    <p className="internship-answer">
                      <strong>Recruiter answer</strong><br />{question.answer}
                    </p>
                  ) : (
                    <p className="management-hint">Waiting for the recruiter to answer.</p>
                  )}
                </article>
              ))}
            </div>
          </section>
          <button
            className="small-action-link"
            onClick={() => {
              setSelectedOpportunityId(null);
              setNotice("");
            }}
            type="button"
          >
            Back to open internships
          </button>
        </section>
      );
    }
    if (!opportunitiesData) return null;
    const locations = Array.from(
      new Set(opportunitiesData.opportunities.map((item) => item.location).filter(Boolean)),
    ).sort();
    const organizations = Array.from(
      new Set(opportunitiesData.opportunities.map((item) => item.organization.name)),
    ).sort();
    return (
      <>
        <div className="welcome-row">
          <div className="welcome-icon" aria-hidden="true">▦</div>
          <div>
            <h1>Internship calendar</h1>
            <p>Explore current openings from organizations in your student portal.</p>
          </div>
        </div>
        <div className="student-opportunities-layout">
          <section className="student-opportunity-results" aria-label="Open internships">
            <div className="opportunity-filter-panel">
              <div className="opportunity-filter-controls">
                <div className="opportunity-filter-field opportunity-filter-search">
                  <label htmlFor="opportunity-search">Search opportunities</label>
                  <input
                    id="opportunity-search"
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Title, organization, or location"
                    type="search"
                    value={search}
                  />
                </div>
                <div className="opportunity-filter-field">
                  <label htmlFor="opportunity-location-filter">Location</label>
                  <select
                    id="opportunity-location-filter"
                    onChange={(event) => setLocationFilter(event.target.value)}
                    value={locationFilter}
                  >
                    <option value="">All locations</option>
                    {locations.map((location) => (
                      <option key={location} value={location}>{location}</option>
                    ))}
                  </select>
                </div>
                <div className="opportunity-filter-field">
                  <label htmlFor="opportunity-organization-filter">Organization</label>
                  <select
                    id="opportunity-organization-filter"
                    onChange={(event) => setOrganizationFilter(event.target.value)}
                    value={organizationFilter}
                  >
                    <option value="">All organizations</option>
                    {organizations.map((organization) => (
                      <option key={organization} value={organization}>{organization}</option>
                    ))}
                  </select>
                </div>
                <button
                  className="opportunity-filter-reset"
                  onClick={() => {
                    setSearch("");
                    setLocationFilter("");
                    setOrganizationFilter("");
                  }}
                  type="button"
                >
                  Clear filters
                </button>
              </div>
              <p className="opportunity-filter-count" role="status" aria-live="polite">
                Showing {filteredOpportunities.length} current opportunit{filteredOpportunities.length === 1 ? "y" : "ies"}
              </p>
            </div>
            <div className="opportunity-calendar-wrap">
              <table className="opportunity-calendar">
                <thead>
                  <tr>
                    <th scope="col">Closing date</th>
                    <th scope="col">Opportunity</th>
                    <th scope="col">Organization</th>
                    <th scope="col">Location</th>
                    <th scope="col">Slots</th>
                    <th scope="col"><span className="visually-hidden">Application</span></th>
                  </tr>
                </thead>
                <tbody>
                  {filteredOpportunities.map((item) => (
                    <tr className="opportunity-calendar-row" key={item.id}>
                      <td className="opportunity-calendar-date">
                        {item.closes_at ? (
                          <time dateTime={item.closes_at}>{displayDate(item.closes_at)}</time>
                        ) : (
                          <span className="opportunity-no-deadline">Not specified</span>
                        )}
                        <small>Deadline</small>
                      </td>
                      <td className="opportunity-calendar-title">
                        <strong>{item.title}</strong>
                        <details className="calendar-description">
                          <summary>Role details</summary>
                          <p>{item.description}</p>
                        </details>
                      </td>
                      <td className="opportunity-calendar-organization">
                        <strong>{item.organization.name}</strong>
                        <small>{item.organization.industry || "Organization"}</small>
                      </td>
                      <td>{item.location || "Not specified"}</td>
                      <td className="opportunity-calendar-slots">{item.slots}</td>
                      <td className="opportunity-calendar-action">
                        {item.applied && <span className="already-applied">Applied</span>}
                        <button
                          className="portal-submit opportunity-action"
                          onClick={() => setSelectedOpportunityId(item.id)}
                          type="button"
                        >
                          View
                        </button>
                      </td>
                    </tr>
                  ))}
                  {!filteredOpportunities.length && (
                    <tr>
                      <td className="opportunity-calendar-empty" colSpan={6}>
                        <strong>No open internships match these filters</strong>
                        <span>Try clearing a filter or check back later.</span>
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
          <aside className="management-card student-request-card" aria-labelledby="student-request-title">
            <h2 id="student-request-title">Request an internship</h2>
            <p>
              Tell an organization what kind of internship you are seeking. You can send{" "}
              {opportunitiesData.requests_remaining} more request
              {opportunitiesData.requests_remaining === 1 ? "" : "s"} in the next 7 days.
            </p>
            {opportunitiesData.organizations.length ? (
              <form className="management-form" onSubmit={(event) => void submitInternshipRequest(event)}>
                <div className="portal-field">
                  <label htmlFor="request-organization">Organization</label>
                  <select id="request-organization" name="organization" required>
                    {opportunitiesData.organizations.map((item) => (
                      <option key={item.id} value={item.id}>{item.name}</option>
                    ))}
                  </select>
                </div>
                <div className="portal-field">
                  <label htmlFor="request-message">What kind of internship are you looking for?</label>
                  <textarea id="request-message" maxLength={2000} name="message" required rows={4} />
                </div>
                <button
                  className="portal-submit"
                  disabled={busy || opportunitiesData.requests_remaining === 0}
                  type="submit"
                >
                  Send request
                </button>
              </form>
            ) : (
              <p className="empty-portal-state">No recruiter organizations are available for internship requests yet.</p>
            )}
          </aside>
        </div>
        <section className="management-card student-request-history-card">
          <h2>Your internship requests</h2>
          <div className="management-list">
            {opportunitiesData.requests.map((item) => (
              <article className="management-list-item" key={item.id}>
                <div>
                  <strong>{item.organization.name} · {item.status_label}</strong>
                  <span>{item.message}</span>
                  {item.response && <small>Recruiter response: {item.response}</small>}
                  {item.invited_opportunity && (
                    <button
                      className="small-action-link"
                      onClick={() => setSelectedOpportunityId(item.invited_opportunity!.id)}
                      type="button"
                    >
                      View invited internship
                    </button>
                  )}
                </div>
              </article>
            ))}
            {!opportunitiesData.requests.length && (
              <p className="empty-portal-state">You have not sent any internship requests.</p>
            )}
          </div>
        </section>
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
  const visibleNavigation = navigation
    .filter((item) => verified || item.page === "home" || item.page === "settings");

  return (
    <PortalShell
      portal="student"
      userName={user.name}
      currentPage={page}
      pageTitle={pageTitle}
      showPageHeading={page !== "opportunities"}
      navigation={visibleNavigation}
      onNavigate={openPage}
      onSignOut={onSignOut}
      legacyUrl={legacyAppUrl}
      error={error}
      notice={notice}
      loading={loading}
    >
      {renderPage()}
    </PortalShell>
  );
}
