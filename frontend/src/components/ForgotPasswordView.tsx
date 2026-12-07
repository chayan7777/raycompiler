import { useState } from "react";
import {
  ArrowLeft,
  Check,
  CheckCircle2,
  Copy,
  KeyRound,
  LogIn,
  Mail,
  Send,
} from "lucide-react";
import { sendForgotPasswordEmail } from "../api";
import type { ForgotPasswordResponse } from "../types";

interface ForgotPasswordViewProps {
  onBackToLogin: () => void;
}

export function ForgotPasswordView({ onBackToLogin }: ForgotPasswordViewProps) {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ForgotPasswordResponse | null>(null);
  const [copied, setCopied] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const clean = email.trim();
    if (!clean || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const response = await sendForgotPasswordEmail(clean);
      setResult(response);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No account found with that registered email."
      );
      setResult(null);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCopyPassword = async () => {
    if (!result?.preview_password) return;
    try {
      await navigator.clipboard.writeText(result.preview_password);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API unavailable in restricted context.
    }
  };

  return (
    <main className="welcome-container">
      <section className="welcome-card forgot-password-card">
        <div className="welcome-emblem-row" style={{ justifyContent: "space-between", width: "100%" }}>
          <button
            type="button"
            className="btn"
            onClick={onBackToLogin}
          >
            <ArrowLeft size={15} />
            Back to Log In
          </button>
          <span className="tech-tag tech-tag-cyan">
            <KeyRound size={13} />
            Account Recovery
          </span>
        </div>

        <div className="forgot-icon-wrap" aria-hidden="true">
          <Mail size={26} color="var(--accent-cyan)" />
        </div>

        <h1 className="forgot-title">Forgot Password</h1>
        <p className="forgot-subtitle">
          Enter the email address registered with your Ray Compiler account and we will send your password to that email.
        </p>

        {error && <div className="profile-error" style={{ width: "100%", textAlign: "left" }}>{error}</div>}

        {result ? (
          <div className="forgot-result-box">
            <div className="forgot-result-head">
              <CheckCircle2 size={20} color="var(--accent-emerald)" />
              <div>
                <strong>
                  {result.delivery === "smtp"
                    ? `Password Sent to ${result.email}`
                    : `Password Generated for ${result.email}`}
                </strong>
                <div className="forgot-result-sub">
                  Account: <code>@{result.username}</code>
                </div>
              </div>
            </div>

            <p className="forgot-result-msg">{result.message}</p>

            {result.delivery === "local_preview" && result.preview_password && (
              <div className="forgot-local-preview">
                <div className="forgot-preview-label">
                  Local Dev Mail Outbox Preview (No SMTP Configured)
                </div>
                <div className="recovery-code-row">
                  <code>{result.preview_password}</code>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => void handleCopyPassword()}
                  >
                    {copied ? <Check size={14} /> : <Copy size={14} />}
                    {copied ? "Copied" : "Copy"}
                  </button>
                </div>
              </div>
            )}

            <div className="forgot-result-actions">
              <button
                type="button"
                className="btn btn-primary"
                onClick={onBackToLogin}
              >
                <LogIn size={15} />
                Log In Now
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setResult(null);
                  setEmail("");
                  setError(null);
                }}
              >
                Try Another Email
              </button>
            </div>
          </div>
        ) : (
          <form className="forgot-form" onSubmit={(e) => void handleSubmit(e)}>
            <label className="form-field" style={{ textAlign: "left" }}>
              <span>Registered Email Address *</span>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                autoFocus
                required
              />
            </label>

            <button
              type="submit"
              className="btn btn-primary forgot-submit-btn"
              disabled={!email.trim() || submitting}
            >
              <Send size={15} />
              {submitting ? "Sending Password..." : "Send Password to Email"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
