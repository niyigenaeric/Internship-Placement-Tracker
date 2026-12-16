import type { MouseEvent, ReactNode } from "react";

export type PortalNavigationItem<Page extends string> = {
  page: Page;
  label: string;
  glyph: string;
  disabled?: boolean;
  count?: number;
};

type PortalShellProps<Page extends string> = {
  portal: "student" | "recruiter";
  userName: string;
  currentPage: Page;
  pageTitle: string;
  showPageHeading?: boolean;
  contentClassName?: string;
  navigation: PortalNavigationItem<Page>[];
  onNavigate: (page: Page) => void;
  onSignOut: () => void;
  signOutDisabled?: boolean;
  legacyUrl: string;
  error: string;
  notice: string;
  loading: boolean;
  children: ReactNode;
};

const logoPath = "/assets/internship-placement-tracker-logo.png";

export default function PortalShell<Page extends string>({
  portal,
  userName,
  currentPage,
  pageTitle,
  showPageHeading = true,
  contentClassName,
  navigation,
  onNavigate,
  onSignOut,
  signOutDisabled = false,
  legacyUrl,
  error,
  notice,
  loading,
  children,
}: PortalShellProps<Page>) {
  const isStudent = portal === "student";
  const homePage = navigation[0]?.page;
  const initial = userName.trim().charAt(0).toUpperCase() || (isStudent ? "S" : "R");

  function navigate(event: MouseEvent<HTMLAnchorElement>, page: Page) {
    event.preventDefault();
    onNavigate(page);
  }

  return (
    <>
      <main className={`dashboard ${portal}-dashboard`}>
        <aside className="sidebar">
          <button
            className="sidebar-brand"
            onClick={() => homePage && onNavigate(homePage)}
            type="button"
          >
            <span className="sidebar-logo">
              <img alt="" src={logoPath} />
            </span>
            {isStudent ? (
              <span>Student<br />Portal</span>
            ) : (
              <span><strong>InternTrack</strong><small>Recruiter portal</small></span>
            )}
          </button>
          {!isStudent && (
            <div className="sidebar-section-label">Organization workspace</div>
          )}
          <nav className="sidebar-nav" aria-label={`${portal} portal navigation`}>
            {navigation.map((item) => (
              <button
                aria-current={currentPage === item.page ? "page" : undefined}
                className={currentPage === item.page ? "active" : ""}
                disabled={item.disabled}
                key={item.page}
                onClick={() => onNavigate(item.page)}
                type="button"
              >
                <span className="nav-glyph" aria-hidden="true">{item.glyph}</span>
                <span className="nav-label">{item.label}</span>
                {item.count ? <span className="nav-count">{item.count}</span> : null}
              </button>
            ))}
          </nav>
          <div className="sidebar-bottom">
            <button disabled={signOutDisabled} onClick={onSignOut} type="button">
              <span className="nav-glyph" aria-hidden="true">↪</span>
              <span className="nav-label">Logout</span>
            </button>
          </div>
        </aside>
        <section className="dashboard-main">
          <header className="dashboard-header">
            <span className={`portal-label ${portal}-label`}>
              {isStudent ? "Student Portal" : "Recruiter workspace"}
            </span>
            <div className="header-actions">
              <div className="user-avatar" aria-hidden="true">{initial}</div>
              <span className="header-name">{userName}</span>
            </div>
          </header>
          <div className={`dashboard-content${contentClassName ? ` ${contentClassName}` : ""}`}>
            {error && (
              <article className="flash-message flash-message-error" role="alert">
                <div className="flash-message-body">
                  <strong className="flash-message-title">Action required</strong>
                  <p className="flash-message-text">{error}</p>
                </div>
              </article>
            )}
            {notice && (
              <article className="flash-message flash-message-success" role="status">
                <div className="flash-message-body">
                  <strong className="flash-message-title">Completed successfully</strong>
                  <p className="flash-message-text">{notice}</p>
                </div>
              </article>
            )}
            {loading ? (
              <p className="loading-message" role="status">
                Loading {pageTitle.toLowerCase()}...
              </p>
            ) : (
              <>
                {showPageHeading && currentPage !== homePage && currentPage !== "opportunity-form" && (
                  <div className="welcome-row portal-page-heading">
                    <div className="welcome-icon" aria-hidden="true">▰</div>
                    <div><h1>{pageTitle}</h1></div>
                  </div>
                )}
                {children}
              </>
            )}
          </div>
        </section>
      </main>
      <footer className="site-footer">
        <div className="site-footer-inner">
          <div className="footer-brand">
            <a className="footer-brand-link" href={legacyUrl}>
              <span className="footer-brand-mark">
                <img alt="" src={logoPath} />
              </span>
              <span><strong>InternTrack</strong><small>Internship Placement Tracker</small></span>
            </a>
            <p>Connecting students, schools, and partner organizations through one clear placement workflow.</p>
          </div>
          <nav className="footer-link-group" aria-label="Workspace links">
            <h2>Workspace</h2>
            {navigation.map((item) => (
              <a
                href={`#${item.page}`}
                key={item.page}
                onClick={(event) => navigate(event, item.page)}
              >
                {item.label}
              </a>
            ))}
          </nav>
          <nav className="footer-link-group" aria-label="Portal links">
            <h2>Portals</h2>
            <a href={`${legacyUrl}/student/login/`}>Student portal</a>
            <a href={`${legacyUrl}/recruiter/login/`}>Recruiter portal</a>
            <a href={`${legacyUrl}/coordinator/login/`}>Coordinator portal</a>
            <a href={`${legacyUrl}/admin-portal/login/`}>System administration</a>
          </nav>
          <div className="footer-link-group footer-support">
            <h2>Account</h2>
            <span>{userName}</span>
            <button disabled={signOutDisabled} onClick={onSignOut} type="button">
              Sign out
            </button>
          </div>
        </div>
        <div className="site-footer-bottom">
          <span>&copy; {new Date().getFullYear()} Internship Placement Tracker</span>
          <span>Built for verified, organized placements</span>
        </div>
      </footer>
    </>
  );
}
