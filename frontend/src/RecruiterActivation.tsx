import { useState } from "react";
import type { FormEvent } from "react";

import { apiFetch } from "./api";

type User = {
  id: number;
  name: string;
  email: string;
  role: string;
};

export default function RecruiterActivation({
  user,
  onSignOut,
}: {
  user: User | null;
  onSignOut: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function activate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      await apiFetch("/api/auth/recruiter-activate/", {
        method: "POST",
        body: JSON.stringify({
          code: formData.get("code"),
          full_name: formData.get("full_name"),
          email: formData.get("email"),
          password: formData.get("password"),
          confirm_password: formData.get("confirm_password"),
        }),
      });
      window.location.assign("/");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Account activation failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <nav className="auth-navbar">
        <a className="brand" href="/">
          <span className="brand-mark" aria-hidden="true">
            <img src="/assets/internship-placement-tracker-logo.png" alt="" />
          </span>
          <span>Internship Placement Tracker</span>
        </a>
      </nav>
      <main className="portal-page">
        <section className="portal-card" aria-labelledby="activation-title" aria-live="polite">
          <header className="portal-card-header">
            <div className="portal-brand">
              <span className="portal-logo" aria-hidden="true">
                <img src="/assets/internship-placement-tracker-logo.png" alt="" />
              </span>
              <span>
                <strong>InternTrack</strong>
                <small>Recruiter account activation</small>
              </span>
            </div>
            <span className="portal-badge">One-time invitation</span>
          </header>
          <div className="portal-content">
            {user ? (
              <>
                <h1 id="activation-title">Sign out to activate</h1>
                <p className="portal-intro">
                  You are signed in as {user.email}. Sign out before using a recruiter invitation code.
                </p>
                <button className="portal-submit" disabled={busy} onClick={onSignOut} type="button">
                  Sign out
                </button>
              </>
            ) : (
              <>
                <h1 id="activation-title">Activate your account</h1>
                <p className="portal-intro">
                  Enter the one-time invitation code provided by your internship coordinator.
                </p>
                {error && <div className="form-error" role="alert">{error}</div>}
                <form className="portal-form" onSubmit={(event) => void activate(event)}>
                  <div className="portal-field">
                    <label htmlFor="activation-code">One-time invitation code</label>
                    <input autoComplete="off" id="activation-code" name="code" required />
                  </div>
                  <div className="portal-field">
                    <label htmlFor="activation-name">Full name</label>
                    <input autoComplete="name" id="activation-name" maxLength={150} name="full_name" required />
                  </div>
                  <div className="portal-field">
                    <label htmlFor="activation-email">Email</label>
                    <input autoComplete="email" id="activation-email" maxLength={254} name="email" required type="email" />
                  </div>
                  <div className="portal-field">
                    <label htmlFor="activation-password">Password (at least 8 characters)</label>
                    <input autoComplete="new-password" id="activation-password" minLength={8} name="password" required type="password" />
                  </div>
                  <div className="portal-field">
                    <label htmlFor="activation-confirm-password">Confirm password</label>
                    <input autoComplete="new-password" id="activation-confirm-password" name="confirm_password" required type="password" />
                  </div>
                  <button className="portal-submit" disabled={busy} type="submit">
                    {busy ? "Activating account..." : "Activate account"}
                  </button>
                </form>
                <p className="portal-switch">Already activated? <a href="/">Sign in</a></p>
              </>
            )}
          </div>
        </section>
      </main>
    </>
  );
}
