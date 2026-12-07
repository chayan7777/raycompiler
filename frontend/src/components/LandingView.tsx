import { ArrowRight, Cloud, Code2, Cpu, FolderGit2, Layers, Terminal } from "lucide-react";
import { getTechStyle } from "../techColors";
import type { CloudWorkspaceState, LanguageSpec, UserProfile } from "../types";
import { LanguageLogo } from "./LanguageLogo";

interface LandingViewProps {
  languages: LanguageSpec[];
  projectCount: number;
  activeProfile?: UserProfile | null;
  cloudWorkspace?: CloudWorkspaceState | null;
  onStartCoding: (languageId?: string) => void;
  onOpenProjects: () => void;
  onResumeCloudWork?: () => void;
}

export function LandingView({
  languages,
  projectCount,
  activeProfile = null,
  cloudWorkspace = null,
  onStartCoding,
  onOpenProjects,
  onResumeCloudWork,
}: LandingViewProps) {
  const canResume = Boolean(
    activeProfile && cloudWorkspace && (cloudWorkspace.draft_code || cloudWorkspace.active_project_id)
  );
  const resumeLang = languages.find((l) => l.id === cloudWorkspace?.draft_language);

  return (
    <main className="landing-container">
      <section className="hero-block">
        <div className="hero-tags-row">
          <span className="tech-tag tech-tag-cyan">
            <Cpu size={13} />
            &lt;MultiLanguage /&gt;
          </span>
          <span className="tech-tag tech-tag-violet">#InstantCompile</span>
          <span className="tech-tag tech-tag-emerald">#CloudWorkspace</span>
        </div>
        <h1 className="hero-title">
          Write, compile &amp; run code in{" "}
          <span className="hero-gradient">every language</span>
        </h1>
        <p className="hero-subtitle">
          Zero setup, instant execution, and persistent project storage. Jump straight into
          coding or pick up right where you left off in your saved workspace.
        </p>
      </section>

      {canResume && cloudWorkspace && onResumeCloudWork && (
        <section className="cloud-resume-banner" aria-label="Resume cloud session">
          <div className="cloud-resume-info">
            <div className="cloud-resume-icon">
              <Cloud size={20} color="var(--accent-cyan)" />
            </div>
            <div>
              <div className="cloud-resume-kicker">
                Synced to @{activeProfile?.username}
              </div>
              <div className="cloud-resume-title">
                Continue &ldquo;{cloudWorkspace.draft_title || "Untitled Work"}&rdquo;
                {resumeLang ? ` • ${resumeLang.name}` : ""}
              </div>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={onResumeCloudWork}
          >
            Resume Work
            <ArrowRight size={15} />
          </button>
        </section>
      )}

      <section className="choice-grid" aria-label="Primary actions">
        <button
          type="button"
          className="choice-card code-card"
          onClick={() => onStartCoding()}
        >
          <div>
            <div className="choice-card-head">
              <div className="choice-icon code">
                <Code2 size={28} />
              </div>
              <span className="tech-tag tech-tag-cyan">&lt;IDE /&gt;</span>
            </div>
            <h2 className="choice-title">Let&apos;s Code</h2>
            <p className="choice-desc">
              Launch the interactive multi-language editor with syntax highlighting,
              built-in AI Bug Finder &amp; Debugger, instant output console, and one-click saving.
            </p>
            <div className="card-tags-row">
              <span className="mini-tag" style={{ color: "#60a5fa", borderColor: "rgba(96,165,250,0.4)" }}>
                Python
              </span>
              <span className="mini-tag" style={{ color: "#818cf8", borderColor: "rgba(129,140,248,0.4)" }}>
                C++
              </span>
              <span className="mini-tag" style={{ color: "#22d3ee", borderColor: "rgba(34,211,238,0.4)" }}>
                TypeScript
              </span>
              <span className="mini-tag" style={{ color: "#fb923c", borderColor: "rgba(251,146,60,0.4)" }}>
                Java
              </span>
            </div>
          </div>
          <div className="choice-footer">
            <span>Open Code Editor</span>
            <ArrowRight size={18} />
          </div>
        </button>

        <button
          type="button"
          className="choice-card projects-card"
          onClick={onOpenProjects}
        >
          <div>
            <div className="choice-card-head">
              <div className="choice-icon projects">
                <FolderGit2 size={28} />
              </div>
              <span className="tech-tag tech-tag-emerald">
                <Layers size={12} />
                Workspace
              </span>
            </div>
            <h2 className="choice-title">Check Your Projects</h2>
            <p className="choice-desc">
              Browse all your saved snippets and programs, filter by language tags, review
              past execution results, and reopen any project in seconds.
            </p>
            <div className="card-tags-row">
              <span className="mini-tag" style={{ color: "#34d399", borderColor: "rgba(52,211,153,0.4)" }}>
                #SavedRuns
              </span>
              <span className="mini-tag" style={{ color: "#c084fc", borderColor: "rgba(192,132,252,0.4)" }}>
                #TagFilter
              </span>
              <span className="mini-tag" style={{ color: "#f472b6", borderColor: "rgba(244,114,182,0.4)" }}>
                #InstantReopen
              </span>
            </div>
          </div>
          <div className="choice-footer">
            <span style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
              View Saved Projects
              <span className="count-badge">{projectCount} saved</span>
            </span>
            <ArrowRight size={18} />
          </div>
        </button>
      </section>

      <section aria-label="Supported languages">
        <div className="lang-strip-label">
          <Terminal size={14} />
          Jump directly into a language tag
        </div>
        <div className="languages-strip">
          {languages.map((lang) => {
            const style = getTechStyle(lang.id);
            return (
              <button
                key={lang.id}
                type="button"
                className="lang-chip"
                style={{
                  background: style.bg,
                  borderColor: style.border,
                  color: style.accent,
                }}
                onClick={() => onStartCoding(lang.id)}
                title={`Open ${lang.name} (${lang.version_hint})`}
              >
                <LanguageLogo languageId={lang.id} size={17} />
                <span>{lang.name}</span>
                <span className="lang-chip-ext">{style.tag}</span>
              </button>
            );
          })}
        </div>
      </section>
    </main>
  );
}
