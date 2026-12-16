import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import { ApiError, apiFetch, legacyAppUrl } from "./api";
import PortalShell, { type PortalNavigationItem } from "./PortalShell";

type User = {
  id: number;
  name: string;
  email: string;
  role: string;
};

type Page =
  | "home"
  | "opportunities"
  | "applications"
  | "questions"
  | "requests"
  | "settings"
  | "opportunity-form";

type Opportunity = {
  id: number;
  organization: { id: number; name: string };
  title: string;
  description: string;
  location: string;
  slots: number;
  status: string;
  status_label: string;
  is_archived: boolean;
  closes_at: string | null;
  closes_at_local: string;
  rejection_reason: string;
  application_count: number;
  accepted_count: number;
};

type Application = {
  id: number;
  status: string;
  status_label: string;
  cover_letter: string;
  acceptance_letter: string;
  rejection_reason: string;
  applied_at: string;
  student: {
    name: string;
    email: string;
    school: string;
    student_number: string | null;
    program: string;
    cohort: string;
  };
  opportunity: { id: number; title: string; organization: string };
  documents: {
    cover_letter: string | null;
    recommendation_letter: string | null;
    decision_letter: string | null;
  };
  status_history: {
    status_label: string;
    note: string;
    changed_by: string | null;
    created_at: string;
  }[];
  placement: {
    id: number;
    start_date: string | null;
    end_date: string | null;
    status: string;
    status_label: string;
  } | null;
};

type RecruiterData = {
  organizations: { id: number; name: string }[];
  summary: {
    opportunities: number;
    open_opportunities: number;
    applications: number;
    pending_applications: number;
    accepted_applications: number;
    pending_questions: number;
    pending_requests: number;
  };
  opportunities: Opportunity[];
  recent_applications: {
    id: number;
    status_label: string;
    applied_at: string;
    student_name: string;
    opportunity: string;
    organization: string;
  }[];
};

type OpportunitiesData = {
  current_opportunities: Opportunity[];
  archived_opportunities: Opportunity[];
  total_application_count: number;
  pending_question_count: number;
  pending_request_count: number;
  can_create: boolean;
};

type ApplicationsData = {
  applications: Application[];
  opportunities: Opportunity[];
  status_choices: { value: string; label: string }[];
  placement_status_choices: { value: string; label: string }[];
  selected_status: string;
  selected_internship: string;
};

type QuestionsData = {
  questions: {
    id: number;
    organization: string;
    opportunity: { id: number; title: string };
    student: { name: string; email: string; program: string };
    question: string;
    answer: string;
    asked_at: string;
    answered_at: string | null;
  }[];
  pending_question_count: number;
};

type RequestsData = {
  requests: {
    id: number;
    organization: { id: number; name: string };
    student: {
      name: string;
      program: string;
      cohort: string;
    };
    message: string;
    status: string;
    status_label: string;
    response: string;
    invited_opportunity: { id: number; title: string } | null;
    eligible_opportunities: { id: number; title: string }[];
    created_at: string;
  }[];
  pending_request_count: number;
};

type SettingsData = {
  organizations: {
    id: number;
    name: string;
    activation_code: string;
    address: string;
    contact_email: string;
    contact_phone: string;
  }[];
};

type RecruiterPortalProps = {
  user: User;
  onSignOut: () => void;
  onSessionExpired: () => void;
};

const navigation: PortalNavigationItem<Page>[] = [
  { page: "home", label: "Dashboard", glyph: "⌂" },
  { page: "opportunities", label: "My internships", glyph: "▰" },
  { page: "applications", label: "Applicants", glyph: "▣" },
  { page: "questions", label: "Questions", glyph: "?" },
  { page: "requests", label: "Internship requests", glyph: "✉" },
  { page: "settings", label: "Settings", glyph: "⚙" },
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

function ApplicationDecisionForm({
  placementStatuses,
  busy,
  onSubmit,
}: {
  placementStatuses: { value: string; label: string }[];
  busy: boolean;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  const [decision, setDecision] = useState("shortlisted");

  return (
    <form
      className="student-form"
      onSubmit={onSubmit}
    >
      <h3>Review application</h3>
      <label>
        Decision
        <select
          name="status"
          onChange={(event) => setDecision(event.target.value)}
          value={decision}
        >
          <option value="shortlisted">Shortlist</option>
          <option value="accepted">Accept</option>
          <option value="rejected">Reject</option>
        </select>
      </label>
      {decision === "rejected" && (
        <label>
          Rejection reason (required)
          <textarea maxLength={2000} name="rejection_reason" required rows={3} />
        </label>
      )}
      {decision === "accepted" && (
        <>
          <label>
            Acceptance letter and offer details (required)
            <textarea maxLength={4000} name="acceptance_letter" required rows={4} />
          </label>
          <div className="date-fields">
            <label>Placement start date<input name="placement_start_date" type="date" /></label>
            <label>Placement end date<input name="placement_end_date" type="date" /></label>
          </div>
          <label>
            Placement status
            <select defaultValue="upcoming" name="placement_status">
              {placementStatuses.map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
          </label>
        </>
      )}
      {decision !== "shortlisted" && (
        <label>
          Signed decision letter (optional; PDF, DOC, or DOCX; max 10 MB)
          <input accept=".pdf,.doc,.docx" name="decision_letter_file" type="file" />
        </label>
      )}
      <button className="primary-button" disabled={busy} type="submit">
        Save decision
      </button>
    </form>
  );
}

export default function RecruiterPortal({
  user,
  onSignOut,
  onSessionExpired,
}: RecruiterPortalProps) {
  const [page, setPage] = useState<Page>("home");
  const [dashboard, setDashboard] = useState<RecruiterData | null>(null);
  const [opportunities, setOpportunities] = useState<OpportunitiesData | null>(null);
  const [applicationsData, setApplicationsData] = useState<ApplicationsData | null>(null);
  const [questions, setQuestions] = useState<QuestionsData | null>(null);
  const [requests, setRequests] = useState<RequestsData | null>(null);
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [editingOpportunity, setEditingOpportunity] = useState<Opportunity | null>(null);
  const [filterStatus, setFilterStatus] = useState("");
  const [filterOpportunity, setFilterOpportunity] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");

    async function loadPage() {
      try {
        if (page === "home") {
          setDashboard(await apiFetch<RecruiterData>("/api/recruiter/dashboard/"));
        } else if (page === "opportunities") {
          setOpportunities(
            await apiFetch<OpportunitiesData>("/api/recruiter/opportunities/"),
          );
        } else if (page === "applications") {
          const query = new URLSearchParams();
          if (filterStatus) query.set("status", filterStatus);
          if (filterOpportunity) query.set("internship", filterOpportunity);
          const queryString = query.toString();
          const suffix = queryString ? `?${queryString}` : "";
          setApplicationsData(
            await apiFetch<ApplicationsData>(`/api/recruiter/applications/${suffix}`),
          );
        } else if (page === "questions") {
          setQuestions(await apiFetch<QuestionsData>("/api/recruiter/questions/"));
        } else if (page === "requests") {
          setRequests(await apiFetch<RequestsData>("/api/recruiter/requests/"));
        } else if (page === "settings") {
          setSettings(await apiFetch<SettingsData>("/api/recruiter/settings/"));
        } else if (page === "opportunity-form") {
          const path = editingOpportunity
            ? `/api/recruiter/opportunities/${editingOpportunity.id}/`
            : "/api/recruiter/opportunities/new/";
          const result = await apiFetch<{
            opportunity: Opportunity | null;
            organization?: string;
          }>(path);
          setEditingOpportunity(result.opportunity);
        }
      } catch (reason) {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) {
          onSessionExpired();
        } else {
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
  }, [
    page,
    reloadKey,
    editingOpportunity?.id,
    filterStatus,
    filterOpportunity,
    onSessionExpired,
  ]);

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

  function openPage(nextPage: Page) {
    setPage(nextPage);
    setNotice("");
    if (nextPage !== "opportunity-form") setEditingOpportunity(null);
  }

  function openOpportunityForm(opportunity: Opportunity | null = null) {
    setEditingOpportunity(opportunity);
    setPage("opportunity-form");
    setNotice("");
  }

  async function submitOpportunity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const path = editingOpportunity
      ? `/api/recruiter/opportunities/${editingOpportunity.id}/`
      : "/api/recruiter/opportunities/new/";
    const saved = await mutate(
      () => apiFetch(path, { method: "POST", body: formData }),
      editingOpportunity
        ? "Listing changes submitted for coordinator approval."
        : "Internship listing submitted for coordinator approval.",
    );
    if (saved) {
      setEditingOpportunity(null);
      setPage("opportunities");
    }
  }

  async function submitDecision(
    event: FormEvent<HTMLFormElement>,
    applicationId: number,
  ) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await mutate(
      () =>
        apiFetch(`/api/recruiter/applications/${applicationId}/decision/`, {
          method: "POST",
          body: data,
        }),
      "Application decision saved.",
    );
  }

  async function submitPlacement(event: FormEvent<HTMLFormElement>, placementId: number) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await mutate(
      () =>
        apiFetch(`/api/recruiter/placements/${placementId}/`, {
          method: "POST",
          body: data,
        }),
      "Placement dates and status updated.",
    );
  }

  async function submitQuestion(event: FormEvent<HTMLFormElement>, questionId: number) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await mutate(
      () =>
        apiFetch(`/api/recruiter/questions/${questionId}/answer/`, {
          method: "POST",
          body: JSON.stringify({ answer: data.get("answer") }),
        }),
      "Your answer was published.",
    );
  }

  async function submitRequest(event: FormEvent<HTMLFormElement>, requestId: number) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await mutate(
      () =>
        apiFetch(`/api/recruiter/requests/${requestId}/respond/`, {
          method: "POST",
          body: JSON.stringify({
            decision: data.get("decision"),
            opportunity: data.get("opportunity"),
            response: data.get("response"),
          }),
        }),
      "Your response was sent to the student.",
    );
  }

  function renderHome() {
    if (!dashboard) return null;
    return (
      <>
        <section className="coordinator-hero recruiter-hero">
          <div>
            <span className="coordinator-eyebrow">
              {dashboard.organizations.length} ORGANIZATION{dashboard.organizations.length === 1 ? "" : "S"} LINKED
            </span>
            <h1>Choose the right candidates for your internships.</h1>
            <p>
              Review applications for your organization, shortlist candidates,
              and make decisions within each internship’s available slots.
            </p>
          </div>
          <button
            className="coordinator-primary-link"
            onClick={() => openPage("applications")}
            type="button"
          >
            Review applicants <span aria-hidden="true">→</span>
          </button>
        </section>
        <section className="coordinator-workload">
          <div className="coordinator-section-heading">
            <div>
              <span className="coordinator-eyebrow">YOUR ORGANIZATION</span>
              <h2>Recruitment at a glance</h2>
            </div>
            <span className="coordinator-updated">Data scoped to your organization membership</span>
          </div>
          <div className="recruiter-stat-grid">
            <button className="recruiter-stat" onClick={() => openPage("opportunities")} type="button">
              <small>Open internships</small>
              <strong>{dashboard.summary.open_opportunities}</strong>
              <span>Published opportunities</span>
            </button>
            <button className="recruiter-stat" onClick={() => openPage("applications")} type="button">
              <small>New applicants</small>
              <strong>{dashboard.summary.pending_applications}</strong>
              <span>Ready for review</span>
            </button>
            <button className="recruiter-stat" onClick={() => openPage("applications")} type="button">
              <small>Selected candidates</small>
              <strong>{dashboard.summary.accepted_applications}</strong>
              <span>Placement records created</span>
            </button>
          </div>
        </section>
        <section className="coordinator-pipeline">
          <div className="coordinator-section-heading">
            <div>
              <span className="coordinator-eyebrow">YOUR PUBLISHED LISTINGS</span>
              <h2>Internship capacity</h2>
            </div>
            <button className="pipeline-link" onClick={() => openPage("opportunities")} type="button">
              View all →
            </button>
          </div>
          <div className="recruiter-opportunity-grid">
            {dashboard.opportunities.slice(0, 4).map((item) => (
              <article className="recruiter-opportunity-card" key={item.id}>
                <div>
                  <span className="recruiter-org-name">{item.organization.name}</span>
                  <h3>{item.title}</h3>
                </div>
                <div className="recruiter-capacity">
                  <span>{item.accepted_count} / {item.slots} slots filled</span>
                  <span>{item.application_count} applicants</span>
                </div>
                <button className="text-button" onClick={() => openPage("applications")} type="button">
                  Review candidates →
                </button>
              </article>
            ))}
            {!dashboard.opportunities.length && (
              <p className="empty-portal-state">
                Your organization does not have any internship listings yet.
              </p>
            )}
          </div>
        </section>
        <section className="activity-card coordinator-activity-card coordinator-recent">
          <div className="card-title">
            <div>
              <span className="coordinator-eyebrow">LATEST CANDIDATES</span>
              <h2>Recent applications</h2>
            </div>
            <button className="pipeline-link" onClick={() => openPage("applications")} type="button">
              View all {dashboard.summary.applications} →
            </button>
          </div>
          <div className="coordinator-application-list">
            {dashboard.recent_applications.length ? (
              dashboard.recent_applications.map((item) => (
                <article className="coordinator-application-item" key={item.id}>
                  <div>
                    <strong>{item.student_name}</strong>
                    <span>{item.opportunity} · {item.organization}</span>
                  </div>
                  <span className="application-status">{item.status_label}</span>
                  <time>{displayDate(item.applied_at)}</time>
                </article>
              ))
            ) : (
              <div className="coordinator-empty-state">
                <span aria-hidden="true">✓</span>
                <strong>No candidates yet</strong>
                <p>Applications for your organization’s internships will appear here.</p>
                <button className="text-button" onClick={() => openPage("opportunities")} type="button">
                  View your internships →
                </button>
              </div>
            )}
          </div>
        </section>
      </>
    );
  }

  function renderOpportunities() {
    if (!opportunities) return null;
    return (
      <div className="recruiter-listings-page">
        <header className="recruiter-listings-hero">
          <div>
            <span className="recruiter-listings-eyebrow">Organization listings</span>
            <h1>My internships</h1>
            <p>
              Manage your positions, review applicants, and keep deadlines up to date.
              Changes to published listings return to coordinator review.
            </p>
          </div>
          {opportunities.can_create && (
            <button
              className="recruiter-create-link"
              onClick={() => openOpportunityForm()}
              type="button"
            >
              <span aria-hidden="true">+</span> Create internship
            </button>
          )}
        </header>

        <div className="recruiter-listing-overview" aria-label="Internship listing summary">
          <div><span>Unarchived positions</span><strong>{opportunities.current_opportunities.length}</strong></div>
          <div><span>Applications received</span><strong>{opportunities.total_application_count}</strong></div>
          <div><span>Archived positions</span><strong>{opportunities.archived_opportunities.length}</strong></div>
        </div>

        <section className="recruiter-listings-section" aria-labelledby="active-positions-title">
          <div className="recruiter-listings-section-heading">
            <div>
              <h2 id="active-positions-title">Current listings</h2>
              <p>Open, pending, and closed positions remain here until you archive them.</p>
            </div>
            <span>{opportunities.current_opportunities.length} position{opportunities.current_opportunities.length === 1 ? "" : "s"}</span>
          </div>
          <div className="recruiter-position-grid">
            {opportunities.current_opportunities.map((item) => (
              <article className="recruiter-position-card" key={item.id}>
                <div className="recruiter-position-heading">
                  <span className="recruiter-org-name">{item.organization.name}</span>
                  <span className={`recruiter-position-status recruiter-position-status-${item.status}`}>
                    {item.status_label}
                  </span>
                </div>
                <div className="recruiter-position-copy">
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                </div>
                {item.rejection_reason && (
                  <p className="recruiter-position-feedback">
                    <strong>Coordinator feedback</strong>{item.rejection_reason}
                  </p>
                )}
                <dl className="recruiter-position-stats">
                  <div><dt>Total slots</dt><dd>{item.slots}</dd></div>
                  <div><dt>Accepted</dt><dd>{item.accepted_count}</dd></div>
                  <div><dt>Applications</dt><dd>{item.application_count}</dd></div>
                  <div><dt>Application deadline</dt><dd>{displayDate(item.closes_at)}</dd></div>
                </dl>
                <div className="recruiter-position-actions">
                  {opportunities.can_create && (
                    <button
                      className="recruiter-position-action recruiter-position-action-primary"
                      onClick={() => openOpportunityForm(item)}
                      type="button"
                    >
                      <strong>Edit listing</strong><span>Edit details or extend the deadline</span>
                    </button>
                  )}
                  {!!item.application_count && (
                    <button
                      className="recruiter-position-action recruiter-position-action-secondary"
                      onClick={() => {
                        setFilterOpportunity(String(item.id));
                        openPage("applications");
                      }}
                      type="button"
                    >
                      <strong>Review applicants</strong><span>{item.application_count} application{item.application_count === 1 ? "" : "s"}</span>
                    </button>
                  )}
                  <button
                    className="recruiter-position-action recruiter-position-action-archive"
                    disabled={busy}
                    onClick={() => {
                      if (!window.confirm("Archive this position? It will stop receiving new applications. Existing applications and review history will be preserved.")) return;
                      void mutate(
                        () =>
                          apiFetch(`/api/recruiter/opportunities/${item.id}/archive/`, {
                            method: "POST",
                          }),
                        "Internship listing archived.",
                      );
                    }}
                    type="button"
                  >
                    <strong>Archive position</strong><span>Remove it from student listings</span>
                  </button>
                </div>
              </article>
            ))}
            {!opportunities.current_opportunities.length && (
              <div className="recruiter-listings-empty">
                <span aria-hidden="true">+</span>
                <h3>No current listings yet</h3>
                <p>Create a listing and submit it for coordinator approval.</p>
                {opportunities.can_create && (
                  <button onClick={() => openOpportunityForm()} type="button">
                    Create your first internship
                  </button>
                )}
              </div>
            )}
          </div>
        </section>

        <section className="recruiter-listings-section recruiter-archived-section" aria-labelledby="archived-positions-title">
          <div className="recruiter-listings-section-heading">
            <div>
              <h2 id="archived-positions-title">Archived positions</h2>
              <p>Archived listings no longer accept new applications. Existing records are retained.</p>
            </div>
            <span>{opportunities.archived_opportunities.length} position{opportunities.archived_opportunities.length === 1 ? "" : "s"}</span>
          </div>
          <div className="recruiter-position-grid">
            {opportunities.archived_opportunities.map((item) => (
              <article className="recruiter-position-card recruiter-position-card-archived" key={item.id}>
                <div className="recruiter-position-heading">
                  <span className="recruiter-org-name">{item.organization.name}</span>
                  <span className="recruiter-position-status recruiter-position-status-archived">Archived</span>
                </div>
                <div className="recruiter-position-copy">
                  <h3>{item.title}</h3>
                  <p>{item.description}</p>
                </div>
                <p className="recruiter-archived-context">Listing workflow status: {item.status_label}</p>
                <dl className="recruiter-position-stats">
                  <div><dt>Total slots</dt><dd>{item.slots}</dd></div>
                  <div><dt>Accepted</dt><dd>{item.accepted_count}</dd></div>
                  <div><dt>Applications</dt><dd>{item.application_count}</dd></div>
                  <div><dt>Application deadline</dt><dd>{displayDate(item.closes_at)}</dd></div>
                </dl>
                <div className="recruiter-position-actions">
                  {opportunities.can_create && (
                    <button
                      className="recruiter-position-action recruiter-position-action-secondary"
                      onClick={() => openOpportunityForm(item)}
                      type="button"
                    >
                      <strong>Edit listing</strong><span>Update details or deadline</span>
                    </button>
                  )}
                  {!!item.application_count && (
                    <button
                      className="recruiter-position-action recruiter-position-action-secondary"
                      onClick={() => {
                        setFilterOpportunity(String(item.id));
                        openPage("applications");
                      }}
                      type="button"
                    >
                      <strong>Review applicants</strong><span>{item.application_count} application{item.application_count === 1 ? "" : "s"}</span>
                    </button>
                  )}
                  <button
                    className="recruiter-position-action recruiter-position-action-restore"
                    disabled={busy}
                    onClick={() => {
                      if (!window.confirm("Restore this position to active listings? If it is approved and its deadline has not passed, students will be able to apply again.")) return;
                      void mutate(
                        () =>
                          apiFetch(`/api/recruiter/opportunities/${item.id}/restore/`, {
                            method: "POST",
                          }),
                        "Internship listing restored.",
                      );
                    }}
                    type="button"
                  >
                    <strong>Restore position</strong><span>Return it to active listings</span>
                  </button>
                </div>
              </article>
            ))}
            {!opportunities.archived_opportunities.length && (
              <p className="recruiter-archived-empty">No positions have been archived.</p>
            )}
          </div>
        </section>
      </div>
    );
  }

  function renderOpportunityForm() {
    return (
      <>
        <div className="welcome-row">
          <div className="welcome-icon" aria-hidden="true">▰</div>
          <div>
            <h1>{editingOpportunity ? "Edit internship listing" : "Create internship listing"}</h1>
            <p>Listings and updates are reviewed by a coordinator before students can see them.</p>
          </div>
        </div>
        <section className="activity-card student-settings-card">
          <form className="profile-settings-form" onSubmit={(event) => void submitOpportunity(event)}>
            <div className="portal-field">
              <label htmlFor="listing-title">Internship title</label>
              <input
                defaultValue={editingOpportunity?.title ?? ""}
                id="listing-title"
                maxLength={200}
                name="title"
                required
              />
            </div>
            <div className="portal-field">
              <label htmlFor="listing-description">Description</label>
              <textarea
                defaultValue={editingOpportunity?.description ?? ""}
                id="listing-description"
                name="description"
                required
                rows={6}
              />
            </div>
            <div className="portal-field">
              <label htmlFor="listing-slots">Available internship slots</label>
              <input
                defaultValue={editingOpportunity?.slots ?? 1}
                id="listing-slots"
                min={1}
                name="slots"
                required
                type="number"
              />
            </div>
            <div className="portal-field">
              <label htmlFor="listing-location">Location</label>
              <input
                defaultValue={editingOpportunity?.location ?? ""}
                id="listing-location"
                maxLength={200}
                name="location"
              />
            </div>
            <div className="portal-field">
              <label htmlFor="listing-deadline">Application deadline</label>
              <input
                defaultValue={editingOpportunity?.closes_at_local ?? ""}
                id="listing-deadline"
                name="closes_at"
                type="datetime-local"
              />
              <small className="form-help-text">
                Choose a future deadline in the organization’s local time.
              </small>
            </div>
            <button className="portal-submit" disabled={busy} type="submit">
              {editingOpportunity ? "Resubmit for approval" : "Submit for approval"}
            </button>
            <button
              className="small-action-link"
              disabled={busy}
              onClick={() => openPage("opportunities")}
              type="button"
            >
              Cancel
            </button>
          </form>
        </section>
      </>
    );
  }

  function renderApplications() {
    if (!applicationsData) return null;
    return (
      <PortalCard title="Applicants">
        <div className="date-fields">
          <label className="search-field">
            Filter by status
            <select
              onChange={(event) => setFilterStatus(event.target.value)}
              value={filterStatus}
            >
              <option value="">All statuses</option>
              {applicationsData.status_choices.map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
          </label>
          <label className="search-field">
            Filter by internship
            <select
              onChange={(event) => setFilterOpportunity(event.target.value)}
              value={filterOpportunity}
            >
              <option value="">All internships</option>
              {applicationsData.opportunities.map((item) => (
                <option key={item.id} value={item.id}>{item.title}</option>
              ))}
            </select>
          </label>
        </div>
        {applicationsData.applications.length ? (
          <div className="student-list">
            {applicationsData.applications.map((application) => (
              <article className="application-card" key={application.id}>
                <div className="student-list-heading">
                  <div>
                    <h3>{application.student.name}</h3>
                    <span>
                      {application.opportunity.organization} · {application.opportunity.title}
                    </span>
                  </div>
                  <span className="application-status">{application.status_label}</span>
                </div>
                <dl className="student-details-list">
                  <div><dt>Email</dt><dd>{application.student.email}</dd></div>
                  <div><dt>School</dt><dd>{application.student.school || "Not provided"}</dd></div>
                  <div><dt>Student #</dt><dd>{application.student.student_number || "Not provided"}</dd></div>
                  <div><dt>Program</dt><dd>{application.student.program || "Not provided"}</dd></div>
                  <div><dt>Cohort</dt><dd>{application.student.cohort || "Not provided"}</dd></div>
                </dl>
                {application.cover_letter && <p>{application.cover_letter}</p>}
                <div className="document-links">
                  {application.documents.cover_letter && <a href={application.documents.cover_letter}>Download cover letter</a>}
                  {application.documents.recommendation_letter && <a href={application.documents.recommendation_letter}>Download recommendation letter</a>}
                  {application.documents.decision_letter && <a href={application.documents.decision_letter}>Download signed decision letter</a>}
                </div>
                {application.acceptance_letter && (
                  <div className="status-callout">
                    <strong>Acceptance offer details</strong>
                    <p>{application.acceptance_letter}</p>
                  </div>
                )}
                {application.rejection_reason && (
                  <div className="status-callout rejection">
                    <strong>Rejection reason</strong>
                    <p>{application.rejection_reason}</p>
                  </div>
                )}
                <details>
                  <summary>Status history</summary>
                  <ul>
                    {application.status_history.map((item, index) => (
                      <li key={`${item.created_at}-${index}`}>
                        {item.status_label} · {displayDate(item.created_at)}
                        {item.changed_by ? ` by ${item.changed_by}` : ""}
                        {item.note ? ` — ${item.note}` : ""}
                      </li>
                    ))}
                  </ul>
                </details>
                {!["accepted", "rejected", "withdrawn"].includes(application.status) && (
                  <ApplicationDecisionForm
                    busy={busy}
                    onSubmit={(event) => void submitDecision(event, application.id)}
                    placementStatuses={applicationsData.placement_status_choices}
                  />
                )}
                {application.placement && (
                  <form
                    className="student-form"
                    onSubmit={(event) => void submitPlacement(event, application.placement!.id)}
                  >
                    <h3>Placement details</h3>
                    <div className="date-fields">
                      <label>
                        Start date
                        <input
                          defaultValue={application.placement.start_date ?? ""}
                          name="start_date"
                          type="date"
                        />
                      </label>
                      <label>
                        End date
                        <input
                          defaultValue={application.placement.end_date ?? ""}
                          name="end_date"
                          type="date"
                        />
                      </label>
                    </div>
                    <label>
                      Placement status
                      <select defaultValue={application.placement.status} name="status">
                        {applicationsData.placement_status_choices.map((item) => (
                          <option key={item.value} value={item.value}>{item.label}</option>
                        ))}
                      </select>
                    </label>
                    <button className="secondary-button" disabled={busy} type="submit">
                      Update placement
                    </button>
                  </form>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p className="empty-state">No applications match these filters.</p>
        )}
      </PortalCard>
    );
  }

  function renderQuestions() {
    if (!questions) return null;
    return (
      <PortalCard title={`Student questions (${questions.pending_question_count} awaiting a reply)`}>
        {questions.questions.length ? (
          <div className="student-list">
            {questions.questions.map((question) => (
              <article className="question-card" key={question.id}>
                <strong>{question.opportunity.title}</strong>
                <p>{question.question}</p>
                <p className="muted">
                  Asked by {question.student.name} ({question.student.email}) ·{" "}
                  {displayDate(question.asked_at)}
                </p>
                {question.answer && <p><strong>Published answer:</strong> {question.answer}</p>}
                <form
                  className="student-form"
                  onSubmit={(event) => void submitQuestion(event, question.id)}
                >
                  <label>
                    Answer (visible to students browsing the listing; no contact details)
                    <textarea
                      defaultValue={question.answer}
                      maxLength={2000}
                      name="answer"
                      required
                      rows={3}
                    />
                  </label>
                  <button className="secondary-button" disabled={busy} type="submit">
                    {question.answered_at ? "Update answer" : "Publish answer"}
                  </button>
                </form>
              </article>
            ))}
          </div>
        ) : (
          <p className="empty-state">No student questions yet.</p>
        )}
      </PortalCard>
    );
  }

  function renderRequests() {
    if (!requests) return null;
    return (
      <PortalCard title={`Internship requests (${requests.pending_request_count} pending)`}>
        {requests.requests.length ? (
          <div className="student-list">
            {requests.requests.map((item) => (
              <article className="request-card" key={item.id}>
                <div className="student-list-heading">
                  <div>
                    <strong>{item.student.name} · {item.organization.name}</strong>
                    <span>{item.status_label} · {displayDate(item.created_at)}</span>
                  </div>
                </div>
                <dl className="student-details-list">
                  <div><dt>Program</dt><dd>{item.student.program || "Not provided"}</dd></div>
                  <div><dt>Cohort</dt><dd>{item.student.cohort || "Not provided"}</dd></div>
                </dl>
                <p>{item.message}</p>
                {item.response && <p><strong>Your response:</strong> {item.response}</p>}
                {item.invited_opportunity && (
                  <p>Invited to apply for {item.invited_opportunity.title}.</p>
                )}
                {item.status === "pending" && (
                  <form
                    className="student-form"
                    onSubmit={(event) => void submitRequest(event, item.id)}
                  >
                    <label>
                      Response
                      <select defaultValue={item.eligible_opportunities.length ? "invited" : "declined"} name="decision">
                        {item.eligible_opportunities.length > 0 && (
                          <option value="invited">Invite to apply</option>
                        )}
                        <option value="declined">Decline request</option>
                      </select>
                    </label>
                    <label>
                      Internship to invite them to
                      <select
                        defaultValue={item.eligible_opportunities[0]?.id ?? ""}
                        name="opportunity"
                      >
                        <option value="">Choose an open internship</option>
                        {item.eligible_opportunities.map((opportunity) => (
                          <option key={opportunity.id} value={opportunity.id}>
                            {opportunity.title}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Reply (optional; do not include phone numbers or email addresses)
                      <textarea maxLength={2000} name="response" rows={3} />
                    </label>
                    <button className="primary-button" disabled={busy} type="submit">
                      Send response
                    </button>
                  </form>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p className="empty-state">There are no internship requests.</p>
        )}
      </PortalCard>
    );
  }

  function renderSettings() {
    if (!settings) return null;
    return (
      <PortalCard title="Recruiter settings">
        {settings.organizations.map((organization) => (
          <article className="application-card" key={organization.id}>
            <h3>{organization.name}</h3>
            <dl className="student-details-list">
              <div><dt>Organization code</dt><dd>{organization.activation_code}</dd></div>
              <div><dt>Address</dt><dd>{organization.address || "Not provided"}</dd></div>
              <div><dt>Contact email</dt><dd>{organization.contact_email || "Not provided"}</dd></div>
              <div><dt>Contact phone</dt><dd>{organization.contact_phone || "Not provided"}</dd></div>
            </dl>
          </article>
        ))}
      </PortalCard>
    );
  }

  function renderPage() {
    switch (page) {
      case "home":
        return renderHome();
      case "opportunities":
        return renderOpportunities();
      case "applications":
        return renderApplications();
      case "questions":
        return renderQuestions();
      case "requests":
        return renderRequests();
      case "settings":
        return renderSettings();
      case "opportunity-form":
        return renderOpportunityForm();
    }
  }

  const pageTitle = navigation.find((item) => item.page === page)?.label ?? "Internship listing";
  const navigationWithCounts = navigation.map((item) => ({
    ...item,
    count:
      item.page === "applications" ? dashboard?.summary.pending_applications :
      item.page === "questions" ? dashboard?.summary.pending_questions :
      item.page === "requests" ? dashboard?.summary.pending_requests :
      undefined,
  }));

  return (
    <PortalShell
      portal="recruiter"
      userName={user.name}
      currentPage={page}
      pageTitle={pageTitle}
      showPageHeading={page !== "opportunities" && page !== "opportunity-form"}
      contentClassName={page === "home" ? "coordinator-home" : undefined}
      navigation={navigationWithCounts}
      onNavigate={openPage}
      onSignOut={onSignOut}
      signOutDisabled={busy}
      legacyUrl={legacyAppUrl}
      error={error}
      notice={notice}
      loading={loading}
    >
      {renderPage()}
    </PortalShell>
  );
}
