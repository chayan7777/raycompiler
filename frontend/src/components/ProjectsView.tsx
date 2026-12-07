import { useMemo, useState } from "react";
import { Code2, Home, Plus, Search } from "lucide-react";
import { getTechStyle } from "../techColors";
import type {
  LanguageSpec,
  Project,
  ProjectVisibility,
  PublicAccessMode,
} from "../types";
import { ProjectCard } from "./ProjectCard";

interface ProjectsViewProps {
  projects: Project[];
  languages: LanguageSpec[];
  loading: boolean;
  onOpenProject: (project: Project) => void;
  onUpdateVisibility: (
    projectId: string,
    visibility: ProjectVisibility,
    publicAccess: PublicAccessMode
  ) => Promise<void>;
  onDeleteProject: (projectId: string) => Promise<void>;
  onCreateNew: () => void;
  onBackHome: () => void;
}

export function ProjectsView({
  projects,
  languages,
  loading,
  onOpenProject,
  onUpdateVisibility,
  onDeleteProject,
  onCreateNew,
  onBackHome,
}: ProjectsViewProps) {
  const [search, setSearch] = useState("");
  const [selectedLanguage, setSelectedLanguage] = useState("all");

  const langMap = useMemo(
    () => Object.fromEntries(languages.map((lang) => [lang.id, lang])),
    [languages]
  );

  const usedLanguages = useMemo(() => {
    const ids = Array.from(new Set(projects.map((p) => p.language)));
    return ids.map((id) => langMap[id]).filter(Boolean);
  }, [projects, langMap]);

  const filteredProjects = useMemo(() => {
    const q = search.trim().toLowerCase();
    return projects.filter((project) => {
      if (selectedLanguage !== "all" && project.language !== selectedLanguage) {
        return false;
      }
      if (!q) return true;
      return (
        project.title.toLowerCase().includes(q) ||
        project.code.toLowerCase().includes(q) ||
        project.language.toLowerCase().includes(q)
      );
    });
  }, [projects, selectedLanguage, search]);

  return (
    <main className="projects-container">
      <div className="projects-header">
        <div>
          <h1 className="projects-title">Your Saved Projects</h1>
          <p className="projects-subtitle">
            Reopen any snippet in the editor, manage Private/Public visibility via the 3-dot menu,
            or organize your workspace.
          </p>
        </div>

        <div style={{ display: "flex", gap: 10 }}>
          <button type="button" className="btn" onClick={onBackHome}>
            <Home size={15} />
            Home
          </button>
          <button type="button" className="btn btn-primary" onClick={onCreateNew}>
            <Plus size={16} />
            Let&apos;s Code
          </button>
        </div>
      </div>

      <div className="filters-bar">
        <div className="search-box">
          <Search size={16} color="var(--text-muted)" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search projects by title or code..."
            aria-label="Search projects"
          />
        </div>

        <div className="filter-pills">
          <button
            type="button"
            className={`nav-pill ${selectedLanguage === "all" ? "active" : ""}`}
            onClick={() => setSelectedLanguage("all")}
          >
            All ({projects.length})
          </button>
          {usedLanguages.map((lang) => {
            const style = getTechStyle(lang.id);
            const active = selectedLanguage === lang.id;
            return (
              <button
                key={lang.id}
                type="button"
                className={`nav-pill ${active ? "active" : ""}`}
                style={
                  active
                    ? {
                        background: style.bg,
                        borderColor: style.border,
                        color: style.accent,
                      }
                    : undefined
                }
                onClick={() => setSelectedLanguage(lang.id)}
              >
                <span
                  style={{
                    width: 7,
                    height: 7,
                    borderRadius: "50%",
                    background: style.accent,
                  }}
                />
                {lang.name}
              </button>
            );
          })}
        </div>
      </div>

      {loading ? (
        <div className="empty-state">Loading your saved projects...</div>
      ) : filteredProjects.length === 0 ? (
        <div className="empty-state">
          <Code2 size={36} color="var(--accent-cyan)" style={{ marginBottom: 12 }} />
          <h2 style={{ margin: "0 0 8px" }}>
            {projects.length === 0 ? "No saved projects yet" : "No matching projects"}
          </h2>
          <p style={{ margin: "0 0 20px", color: "var(--text-secondary)" }}>
            {projects.length === 0
              ? "Write your first program and click Save Project to see it here."
              : "Try clearing your search filter or picking another language."}
          </p>
          <button type="button" className="btn btn-primary" onClick={onCreateNew}>
            <Plus size={16} />
            Start Coding
          </button>
        </div>
      ) : (
        <div className="projects-grid">
          {filteredProjects.map((project) => (
            <ProjectCard
              key={project.id}
              project={project}
              language={langMap[project.language]}
              onOpenProject={onOpenProject}
              onUpdateVisibility={onUpdateVisibility}
              onDeleteProject={onDeleteProject}
            />
          ))}
        </div>
      )}
    </main>
  );
}
