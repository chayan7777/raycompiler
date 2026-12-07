import { useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Code2, FolderPlus } from "lucide-react";
import { getTechStyle } from "../techColors";
import type { LanguageSpec } from "../types";
import { LanguageLogo } from "./LanguageLogo";

interface LanguageStepProps {
  languages: LanguageSpec[];
  onSelectLanguage: (languageId: string) => void;
  onBackHome: () => void;
}

export function LanguageSelectStep({
  languages,
  onSelectLanguage,
  onBackHome,
}: LanguageStepProps) {
  return (
    <main className="setup-container">
      <div className="setup-header">
        <div className="setup-steps-pill">
          <span className="tech-tag tech-tag-cyan">Step 1 of 2</span>
          <span className="setup-step-muted">Select Language</span>
        </div>
        <h1 className="setup-title">Choose your programming language</h1>
        <p className="setup-subtitle">
          Pick the language you want to write and compile. Next, you&apos;ll name your project.
        </p>
      </div>

      <div className="language-picker-grid">
        {languages.map((lang) => {
          const style = getTechStyle(lang.id);
          return (
            <button
              key={lang.id}
              type="button"
              className="language-pick-card"
              onClick={() => onSelectLanguage(lang.id)}
              style={{
                borderColor: style.border,
              }}
            >
              <div className="language-pick-top">
                <div
                  className="language-pick-logo"
                  style={{
                    background: style.bg,
                    borderColor: style.border,
                  }}
                >
                  <LanguageLogo languageId={lang.id} size={34} />
                </div>
                <span
                  className="mini-tag"
                  style={{
                    color: style.accent,
                    borderColor: style.border,
                    background: style.bg,
                  }}
                >
                  {style.tag}
                </span>
              </div>
              <div>
                <div className="language-pick-name">{lang.name}</div>
                <div className="language-pick-hint">{lang.version_hint}</div>
              </div>
              <div className="language-pick-cta" style={{ color: style.accent }}>
                <span>Select {lang.name}</span>
                <ArrowRight size={15} />
              </div>
            </button>
          );
        })}
      </div>

      <div className="setup-footer-actions">
        <button type="button" className="btn" onClick={onBackHome}>
          <ArrowLeft size={15} />
          Back to Home
        </button>
      </div>
    </main>
  );
}

interface NameStepProps {
  language: LanguageSpec;
  initialName: string;
  onConfirmName: (projectName: string) => void;
  onChangeLanguage: () => void;
}

export function ProjectNameStep({
  language,
  initialName,
  onConfirmName,
  onChangeLanguage,
}: NameStepProps) {
  const [name, setName] = useState(initialName);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const style = getTechStyle(language.id);

  useEffect(() => {
    inputRef.current?.focus();
    inputRef.current?.select();
  }, []);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = name.trim() || `Untitled ${language.name}`;
    onConfirmName(clean);
  };

  return (
    <main className="setup-container setup-narrow">
      <div className="setup-header">
        <div className="setup-steps-pill">
          <span className="tech-tag tech-tag-violet">Step 2 of 2</span>
          <span className="setup-step-muted">Name Your Project</span>
        </div>
        <h1 className="setup-title">Give your project a name</h1>
        <p className="setup-subtitle">
          You selected <strong>{language.name}</strong>. Name your project to launch the compiler workspace.
        </p>
      </div>

      <form className="project-name-card" onSubmit={handleSubmit}>
        <div className="selected-lang-banner" style={{ borderColor: style.border, background: style.bg }}>
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <LanguageLogo languageId={language.id} size={36} />
            <div>
              <div style={{ fontWeight: 700, fontSize: "1.05rem", color: "var(--text-primary)" }}>
                {language.name}
              </div>
              <div style={{ fontSize: "0.82rem", color: style.accent, fontFamily: "var(--font-mono)" }}>
                {language.version_hint} • {language.filename}
              </div>
            </div>
          </div>

          <button type="button" className="btn" onClick={onChangeLanguage}>
            Change
          </button>
        </div>

        <label className="form-field">
          <span>Project Name</span>
          <input
            ref={inputRef}
            type="text"
            className="setup-name-input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={`e.g. My ${language.name} Algorithm`}
            maxLength={120}
          />
        </label>

        <div className="setup-name-actions">
          <button type="button" className="btn" onClick={onChangeLanguage}>
            <ArrowLeft size={15} />
            Back to Languages
          </button>
          <button type="submit" className="btn btn-primary">
            <FolderPlus size={16} />
            Start Coding
            <Code2 size={16} />
          </button>
        </div>
      </form>
    </main>
  );
}
