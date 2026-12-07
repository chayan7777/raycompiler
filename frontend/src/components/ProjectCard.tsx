import { useState } from "react";
import {
  Code2,
  Edit3,
  Eye,
  Globe,
  Lock,
  MoreVertical,
  Play,
  Trash2,
} from "lucide-react";
import { getTechStyle } from "../techColors";
import { HighlightedCode } from "./HighlightedCode";
import type {
  LanguageSpec,
  Project,
  ProjectVisibility,
  PublicAccessMode,
} from "../types";

interface ProjectCardProps {
  project: Project;
  language?: LanguageSpec;
  onOpenProject: (project: Project) => void;
  onUpdateVisibility?: (
    projectId: string,
    visibility: ProjectVisibility,
    publicAccess: PublicAccessMode
  ) => Promise<void>;
  onDeleteProject?: (projectId: string) => Promise<void>;
}

export function ProjectCard({
  project,
  language,
  onOpenProject,
  onUpdateVisibility,
  onDeleteProject,
}: ProjectCardProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [visibilityOpen, setVisibilityOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);

  const langName = language?.name ?? project.language;
  const techStyle = getTechStyle(project.language);
  const isOwner = project.is_owner !== false;
  const isReadOnly = !isOwner && project.access_mode === "view";

  const statusClass =
    project.last_status === "success"
      ? "badge-success"
      : project.last_status === "idle"
      ? "badge-neutral"
      : "badge-error";

  const formatDate = (iso: string) => {
    const parsed = new Date(iso);
    if (Number.isNaN(parsed.getTime())) return iso;
    return parsed.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const handleSetVisibility = async (
    visibility: ProjectVisibility,
    publicAccess: PublicAccessMode
  ) => {
    if (!onUpdateVisibility || busy) return;
    setBusy(true);
    try {
      await onUpdateVisibility(project.id, visibility, publicAccess);
      setMenuOpen(false);
      setVisibilityOpen(false);
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async () => {
    if (!onDeleteProject || busy) return;
    setBusy(true);
    try {
      await onDeleteProject(project.id);
    } finally {
      setBusy(false);
      setConfirmDelete(false);
      setMenuOpen(false);
    }
  };

  return (
    <article className="project-card">
      <div className="project-card-top">
        <div style={{ minWidth: 0, flex: 1 }}>
          <h3 className="project-card-title">{project.title}</h3>
          <div className="project-meta">Updated {formatDate(project.updated_at)}</div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span
            className="badge"
            style={{
              background: techStyle.bg,
              border: `1px solid ${techStyle.border}`,
              color: techStyle.accent,
            }}
          >
            {langName}
          </span>

          {isOwner && onUpdateVisibility && (
            <div className="card-menu-anchor">
              <button
                type="button"
                className="dots-menu-btn"
                aria-label={`Project options for ${project.title}`}
                onClick={() => {
                  setMenuOpen((prev) => !prev);
                  setVisibilityOpen(false);
                  setConfirmDelete(false);
                }}
              >
                <MoreVertical size={16} />
              </button>

              {menuOpen && (
                <div className="card-dropdown-menu" role="menu">
                  <button
                    type="button"
                    className="dropdown-item"
                    onClick={() => {
                      setMenuOpen(false);
                      onOpenProject(project);
                    }}
                  >
                    <Edit3 size={14} />
                    Edit
                  </button>

                  <button
                    type="button"
                    className="dropdown-item"
                    onClick={() => setVisibilityOpen((prev) => !prev)}
                  >
                    {project.visibility === "public" ? <Globe size={14} /> : <Lock size={14} />}
                    Visibility ({project.visibility === "public" ? "Public" : "Private"})
                  </button>

                  {visibilityOpen && (
                    <div className="visibility-submenu">
                      <button
                        type="button"
                        className={`dropdown-subitem ${
                          project.visibility === "private" ? "selected" : ""
                        }`}
                        disabled={busy}
                        onClick={() => void handleSetVisibility("private", project.public_access)}
                      >
                        <Lock size={13} />
                        <div>
                          <div>Private</div>
                          <small>Only you can view</small>
                        </div>
                      </button>

                      <button
                        type="button"
                        className={`dropdown-subitem ${
                          project.visibility === "public" && project.public_access === "view"
                            ? "selected"
                            : ""
                        }`}
                        disabled={busy}
                        onClick={() => void handleSetVisibility("public", "view")}
                      >
                        <Eye size={13} />
                        <div>
                          <div>Public — Only View</div>
                          <small>Friends can see &amp; run</small>
                        </div>
                      </button>

                      <button
                        type="button"
                        className={`dropdown-subitem ${
                          project.visibility === "public" && project.public_access === "edit"
                            ? "selected"
                            : ""
                        }`}
                        disabled={busy}
                        onClick={() => void handleSetVisibility("public", "edit")}
                      >
                        <Globe size={13} />
                        <div>
                          <div>Public — View &amp; Edit</div>
                          <small>Friends can view, edit &amp; run</small>
                        </div>
                      </button>
                    </div>
                  )}

                  {onDeleteProject && (
                    <>
                      <div className="dropdown-divider" />
                      {confirmDelete ? (
                        <div className="dropdown-confirm-row">
                          <button
                            type="button"
                            className="btn btn-danger"
                            style={{ padding: "5px 9px", fontSize: "0.78rem" }}
                            disabled={busy}
                            onClick={() => void handleDelete()}
                          >
                            {busy ? "Deleting..." : "Confirm Delete"}
                          </button>
                          <button
                            type="button"
                            className="btn"
                            style={{ padding: "5px 9px", fontSize: "0.78rem" }}
                            onClick={() => setConfirmDelete(false)}
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          className="dropdown-item danger"
                          onClick={() => setConfirmDelete(true)}
                        >
                          <Trash2 size={14} />
                          Delete
                        </button>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        {project.visibility === "public" ? (
          <span className="mini-tag" style={{ color: "#34d399", borderColor: "rgba(52,211,153,0.4)" }}>
            {project.public_access === "edit" ? "Public • View & Edit" : "Public • Only View"}
          </span>
        ) : (
          <span className="mini-tag" style={{ color: "#94a3b8", borderColor: "rgba(148,163,184,0.3)" }}>
            Private
          </span>
        )}
        {project.last_status !== "idle" && (
          <span className={`badge ${statusClass}`}>{project.last_status}</span>
        )}
      </div>

      <HighlightedCode
        className="project-preview"
        language={language?.monaco_id ?? project.language}
        code={project.code.split("\n").slice(0, 5).join("\n")}
      />

      <div className="project-card-footer">
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => onOpenProject(project)}
        >
          {isReadOnly ? <Play size={15} /> : <Code2 size={15} />}
          {isReadOnly ? "View & Run" : "Open in Editor"}
        </button>
      </div>
    </article>
  );
}
