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
  const [showPassword, setShowPassword] = useState(false);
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

  const signUpUrl = `${legacyAppUrl}/accounts/signup/`;
  const passwordResetUrl = `${legacyAppUrl}/accounts/password/reset/`;

  return (
    <>
      <nav className="auth-navbar">
        <a className="brand" href="/">
          <span className="brand-mark" aria-hidden="true">
            <img src="/assets/internship-placement-tracker-logo.png" alt="" />
          </span>
          <span>Internship Placement Tracker</span>
        </a>
        <div className="auth-nav-links">
          {!user ? (
            <>
              <a href="/">Sign in</a>
              <a className="signup-link" href={signUpUrl}>Sign Up</a>
            </>
          ) : (
            <button className="quiet-button" disabled={busy} onClick={signOut}>
              Sign out
            </button>
          )}
        </div>
      </nav>
      <main className="portal-page">
        <section className="portal-card" aria-labelledby="login-title" aria-live="polite">
          <header className="portal-card-header">
            <div className="portal-brand">
              <span className="portal-logo" aria-hidden="true">
                <img src="/assets/internship-placement-tracker-logo.png" alt="" />
              </span>
              <span>
                <strong>InternTrack</strong>
                <small>Internship Placement Tracker</small>
              </span>
            </div>
            <span className="portal-badge">Secure sign in</span>
          </header>
          <div className="portal-content">
            {user ? (
              <>
                <h1 id="login-title">Welcome, {user.name}</h1>
                <p className="portal-intro">{user.email}</p>
                {user.student && (
                  <p className="status">
                    Account review: {user.student.verification_status}
                  </p>
                )}
                <p className="portal-security">
                  Your account role determines which workspace opens after sign in.
                </p>
                <a className="portal-switch" href={legacyAppUrl}>
                  Open the current full portal
                </a>
                {error && <p className="form-error" role="alert">{error}</p>}
              </>
            ) : (
              <>
                <h1 id="login-title">Welcome back</h1>
                <p className="portal-intro">
                  Sign in with your account and we will take you to the right workspace.
                </p>
                {error && <div className="form-error" role="alert">{error}</div>}
                <form className="portal-form" onSubmit={signIn}>
                  <div className="portal-field">
                    <label htmlFor="login-username">
                      Email, verified student code, or organization code
                    </label>
                    <input
                      autoComplete="username"
                      autoFocus
                      id="login-username"
                      onChange={(event) => setUsername(event.target.value)}
                      placeholder="Email address or login code"
                      required
                      value={username}
                    />
                  </div>
                  <div className="portal-field">
                    <label htmlFor="login-password">Password</label>
                    <div className="portal-password-input">
                      <input
                        autoComplete="current-password"
                        id="login-password"
                        onChange={(event) => setPassword(event.target.value)}
                        placeholder="Enter your password"
                        required
                        type={showPassword ? "text" : "password"}
                        value={password}
                      />
                      <button
                        aria-label={showPassword ? "Hide password" : "Show password"}
                        className="portal-eye"
                        onClick={() => setShowPassword((visible) => !visible)}
                        type="button"
                      >
                        <svg viewBox="0 0 24 24" aria-hidden="true">
                          <path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6S2 12 2 12Z" />
                          <circle cx="12" cy="12" r="2.5" />
                        </svg>
                      </button>
                    </div>
                  </div>
                  <div className="portal-options">
                    <label><input type="checkbox" name="remember" /> <span>Remember me</span></label>
                    <a href={passwordResetUrl}>Forgot password?</a>
                  </div>
                  <button className="portal-submit" disabled={busy} type="submit">
                    {busy ? "Please wait..." : "Sign in"}
                  </button>
                </form>
                <p className="portal-switch">
                  New student or recruiter? <a href={signUpUrl}>Create an account</a>
                </p>
                <p className="portal-security">
                  Your account role determines which workspace opens after sign in.
                </p>
                <p className="portal-switch">
                  Have a recruiter invitation? <a href="/recruiter/activate/">Activate your account</a>
                </p>
              </>
            )}
          </div>
        </section>
      </main>
    </>
  );
}
