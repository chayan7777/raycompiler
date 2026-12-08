import {
  ArrowRight,
  CheckCircle2,
  Code2,
  Globe,
  Layers,
  LogIn,
  ShieldCheck,
  Sparkles,
  UserPlus,
  Zap,
} from "lucide-react";
import rayLogo from "../assets/ray-logo.png";
import type { LanguageSpec, UserProfile } from "../types";
import { LanguageLogo } from "./LanguageLogo";

interface WelcomeViewProps {
  languages: LanguageSpec[];
  onStart: () => void;
}

export function WelcomeView({ languages, onStart }: WelcomeViewProps) {
  return (
    <main className="welcome-container">
      <section className="welcome-card">
        <div className="welcome-emblem-row">
          <div className="welcome-emblem-box" aria-hidden="true">
            <img
              src={rayLogo}
              alt="Ray Compiler logo"
              className="brand-logo-img"
            />
          </div>
          <span className="tech-tag tech-tag-cyan">
            <Sparkles size={13} />
            Next-Gen Multi-Language Studio
          </span>
        </div>

        <h1 className="welcome-title">
          Welcome to <span className="welcome-brand-accent">Ray Compiler</span>
        </h1>

        <p className="welcome-subtitle">
          A refined, lightning-fast workspace to write, compile, and run code across
          modern programming languages — complete with on-demand libraries, personal
          projects, and real-time friend collaboration.
        </p>

        <div className="welcome-highlights">
          <div className="welcome-highlight-pill">
            <Zap size={15} color="var(--accent-cyan)" />
            <span>Instant Multi-Language Execution</span>
          </div>
          <div className="welcome-highlight-pill">
            <Layers size={15} color="var(--accent-violet)" />
            <span>Auto-Loading Libraries &amp; Packages</span>
          </div>
          <div className="welcome-highlight-pill">
            <Globe size={15} color="var(--accent-emerald)" />
            <span>Private &amp; Public Friend Sharing</span>
          </div>
        </div>

        <div className="welcome-cta-row">
          <button
            type="button"
            className="btn btn-primary welcome-start-btn"
            onClick={onStart}
          >
            <span>Let&apos;s Start</span>
            <ArrowRight size={19} />
          </button>
        </div>

        {languages.length > 0 && (
          <div className="welcome-langs-dock" aria-label="Included language runtimes">
            {languages.slice(0, 8).map((lang) => (
              <span key={lang.id} className="welcome-lang-badge" title={lang.name}>
                <LanguageLogo languageId={lang.id} size={20} />
              </span>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}

interface AuthChoiceViewProps {
  activeProfile: UserProfile | null;
  onCreateAccount: () => void;
  onSignIn: () => void;
  onContinueWithoutAccount: () => void;
  onContinueWithProfile: () => void;
}

export function AuthChoiceView({
  activeProfile,
  onCreateAccount,
  onSignIn,
  onContinueWithoutAccount,
  onContinueWithProfile,
}: AuthChoiceViewProps) {
  return (
    <main className="landing-container">
      <section className="hero-block">
        <div className="hero-tags-row">
          <span className="tech-tag tech-tag-violet">
            <ShieldCheck size={13} />
            Choose Your Workspace Mode
          </span>
        </div>
        <h1 className="hero-title">
          How would you like to{" "}
          <span className="hero-gradient">continue</span>?
        </h1>
        <p className="hero-subtitle">
          Create a personal profile to save projects privately, connect with friends,
          and share code — or jump straight in without an account.
        </p>
      </section>

      {activeProfile && (
        <div className="active-session-banner">
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <CheckCircle2 size={20} color="var(--accent-emerald)" />
            <div>
              <strong>Signed in as {activeProfile.name}</strong>
              <span
                style={{
                  marginLeft: 8,
                  color: "var(--accent-cyan)",
                  fontFamily: "var(--font-mono)",
                  fontSize: "0.84rem",
                }}
              >
                @{activeProfile.username}
              </span>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={onContinueWithProfile}
          >
            Continue to Workspace
            <ArrowRight size={16} />
          </button>
        </div>
      )}

      <section className="choice-grid" aria-label="Account options">
        <div className="choice-card code-card" style={{ cursor: "default" }}>
          <div>
            <div className="choice-card-head">
              <div className="choice-icon code">
                <UserPlus size={28} />
              </div>
              <span className="tech-tag tech-tag-cyan">Recommended</span>
            </div>
            <h2 className="choice-title">Create Your Account</h2>
            <p className="choice-desc">
              Claim a unique username protected by a passkey. Keep projects private or
              share them with friends as Only View or View &amp; Edit.
            </p>
            <div className="card-tags-row">
              <span className="mini-tag" style={{ color: "var(--tag-cyan-text)" }}>
                #UniqueUsername
              </span>
              <span className="mini-tag" style={{ color: "var(--tag-violet-text)" }}>
                #PasskeyProtected
              </span>
              <span className="mini-tag" style={{ color: "var(--tag-emerald-text)" }}>
                #FriendsSharing
              </span>
            </div>
          </div>

          <div className="auth-card-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={onCreateAccount}
            >
              <UserPlus size={16} />
              Create Your Account
              <ArrowRight size={16} />
            </button>
            <button
              type="button"
              className="btn"
              onClick={onSignIn}
            >
              <LogIn size={15} />
              Sign In
            </button>
          </div>
        </div>

        <button
          type="button"
          className="choice-card projects-card"
          onClick={onContinueWithoutAccount}
        >
          <div>
            <div className="choice-card-head">
              <div className="choice-icon projects">
                <Code2 size={28} />
              </div>
              <span className="tech-tag tech-tag-emerald">Instant Access</span>
            </div>
            <h2 className="choice-title">Use Without Any Account</h2>
            <p className="choice-desc">
              Skip account setup and open the multi-language compiler immediately. Write,
              compile, load libraries, and manage local workspace projects right away.
            </p>
            <div className="card-tags-row">
              <span className="mini-tag" style={{ color: "var(--tag-emerald-text)" }}>
                #NoSignUp
              </span>
              <span className="mini-tag" style={{ color: "var(--tag-cyan-text)" }}>
                #InstantCompiler
              </span>
            </div>
          </div>
          <div className="choice-footer">
            <span>Continue as Guest</span>
            <ArrowRight size={18} />
          </div>
        </button>
      </section>
    </main>
  );
}
