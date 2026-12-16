import { useEffect, useState } from "react";
import type { FormEvent } from "react";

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

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
const legacyAppUrl = (import.meta.env.VITE_LEGACY_APP_URL ?? apiBaseUrl).replace(
  /\/$/,
);

async function getCsrfToken(): Promise<string> {
  const response = await fetch(`${apiBaseUrl}/api/auth/csrf/`, {
    credentials: "include",
  });
  if (!response.ok) {
    throw new Error("Could not start a secure session. Please try again.");
  }
  const result = (await response.json()) as { csrfToken: string };
  return result.csrfToken;
}

async function readUser(): Promise<User | null> {
  const response = await fetch(`${apiBaseUrl}/api/auth/me/`, {
    credentials: "include",
  });
  if (response.status === 401) {
    return null;
  }
  if (!response.ok) {
    throw new Error("Could not load your account.");
  }
  return (await response.json()) as User;
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    readUser()
      .then(setUser)
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Could not load your account.");
      });
  }, []);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch(`${apiBaseUrl}/api/auth/login/`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ username, password }),
      });
      if (!response.ok) {
        throw new Error(
          response.status === 400
            ? "Check your sign-in details and try again."
            : "Sign-in failed. Please try again.",
        );
      }
      setUser((await response.json()) as User);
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
      const csrfToken = await getCsrfToken();
      const response = await fetch(`${apiBaseUrl}/api/auth/logout/`, {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRFToken": csrfToken },
      });
      if (!response.ok) {
        throw new Error("Sign-out failed. Please try again.");
      }
      setUser(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-out failed.");
    } finally {
      setBusy(false);
    }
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
          </>
        )}
        {user && error && <p className="error" role="alert">{error}</p>}
      </section>
    </main>
  );
}
