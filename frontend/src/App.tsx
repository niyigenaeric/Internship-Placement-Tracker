import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, apiFetch, legacyAppUrl } from "./api";
import RecruiterActivation from "./RecruiterActivation";
import RecruiterPortal from "./RecruiterPortal";
import StudentPortal from "./StudentPortal";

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

async function readUser(): Promise<User | null> {
  try {
    return await apiFetch<User>("/api/auth/me/");
  } catch (reason) {
    if (reason instanceof ApiError && reason.status === 401) {
      return null;
    }
    throw reason;
  }
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const handleSessionExpired = useCallback(() => setUser(null), []);
  const isRecruiterActivation =
    window.location.pathname.replace(/\/$/, "") === "/recruiter/activate";

  useEffect(() => {
    readUser()
      .then(setUser)
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Could not load your account.");
      })
      .finally(() => setAuthReady(true));
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const signedInUser = await apiFetch<User>("/api/auth/login/", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setUser(signedInUser);
      setPassword("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setBusy(true);
    setError("");
    try {
      await apiFetch("/api/auth/logout/", { method: "POST" });
      setUser(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-out failed.");
    } finally {
      setBusy(false);
    }
  }

  if (!authReady) {
    return <main className="page"><p className="loading-message">Checking your session...</p></main>;
  }

  if (isRecruiterActivation) {
    return <RecruiterActivation onSignOut={signOut} user={user} />;
  }

  if (user?.role === "student" && user.student) {
    return (
      <StudentPortal
        onSessionExpired={handleSessionExpired}
        onSignOut={signOut}
        user={user}
      />
    );
  }

  if (user?.role === "recruiter") {
    return (
      <RecruiterPortal
        onSessionExpired={handleSessionExpired}
        onSignOut={signOut}
        user={user}
      />
    );
  }

  return (
    <main className="page">
      <header className="topbar">
        <a className="brand" href="/">
          Internship Placement Tracker
        </a>
        {user && (
          <button className="quiet-button" disabled={busy} onClick={signOut}>
            Sign out
          </button>
        )}
      </header>
      <section className="panel" aria-live="polite">
        {user ? (
          <>
            <p className="eyebrow">{user.role} portal</p>
            <h1>Welcome, {user.name}</h1>
            <p className="muted">{user.email}</p>
            {user.student && (
              <p className="status">
                Account review: {user.student.verification_status}
              </p>
            )}
            <p className="migration-note">
              Your existing portal remains available while its workflows are
              migrated into this frontend.
            </p>
            <a className="legacy-link" href={legacyAppUrl}>
              Open the current full portal
            </a>
          </>
        ) : (
          <>
            <p className="eyebrow">Secure account access</p>
            <h1>Sign in</h1>
            <p className="muted">
              Use your email, student login code, or organization login code.
            </p>
            <form className="sign-in-form" onSubmit={signIn}>
              <label>
                Email or login code
                <input
                  autoComplete="username"
                  onChange={(event) => setUsername(event.target.value)}
                  required
                  value={username}
                />
              </label>
              <label>
                Password
                <input
                  autoComplete="current-password"
                  onChange={(event) => setPassword(event.target.value)}
                  required
                  type="password"
                  value={password}
                />
              </label>
              {error && <p className="error" role="alert">{error}</p>}
              <button className="primary-button" disabled={busy} type="submit">
                {busy ? "Please wait..." : "Sign in"}
              </button>
            </form>
            <p className="muted">
              Have a recruiter invitation?{" "}
              <a href="/recruiter/activate/">Activate your account</a>
            </p>
          </>
        )}
        {user && error && <p className="error" role="alert">{error}</p>}
      </section>
    </main>
  );
}
