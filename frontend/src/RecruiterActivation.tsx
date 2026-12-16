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
    <main className="page">
      <header className="topbar">
        <a className="brand" href="/">Internship Placement Tracker</a>
        {user && (
          <button className="quiet-button" disabled={busy} onClick={onSignOut}>
            Sign out
          </button>
        )}
      </header>
      <section className="panel" aria-live="polite">
        {user ? (
          <>
            <p className="eyebrow">Recruiter account activation</p>
            <h1>Sign out to activate</h1>
            <p className="muted">
              You are currently signed in as {user.email}. Sign out before using
              a recruiter invitation code.
            </p>
          </>
        ) : (
          <>
            <p className="eyebrow">Recruiter account activation</p>
            <h1>Activate your account</h1>
            <p className="muted">
              Enter the one-time invitation code provided by your internship
              coordinator.
            </p>
            <form className="sign-in-form" onSubmit={(event) => void activate(event)}>
              <label>
                One-time invitation code
                <input autoComplete="off" name="code" required />
              </label>
              <label>
                Full name
                <input autoComplete="name" maxLength={150} name="full_name" required />
              </label>
              <label>
                Email
                <input autoComplete="email" maxLength={254} name="email" required type="email" />
              </label>
              <label>
                Password (at least 8 characters)
                <input autoComplete="new-password" minLength={8} name="password" required type="password" />
              </label>
              <label>
                Confirm password
                <input autoComplete="new-password" name="confirm_password" required type="password" />
              </label>
              {error && <p className="error" role="alert">{error}</p>}
              <button className="primary-button" disabled={busy} type="submit">
                {busy ? "Activating account..." : "Activate account"}
              </button>
            </form>
            <p className="muted">
              Already activated? <a href="/">Sign in</a>
            </p>
          </>
        )}
      </section>
    </main>
  );
}
