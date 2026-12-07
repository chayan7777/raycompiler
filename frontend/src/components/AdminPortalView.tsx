import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  Check,
  Code2,
  Copy,
  FolderGit2,
  KeyRound,
  Lock,
  LogIn,
  MessageSquare,
  Search,
  ShieldCheck,
  Trash2,
  Users,
  X,
} from "lucide-react";
import {
  adminDeleteUserAccount,
  changeAdminPasswordApi,
  deleteProject,
  fetchAdminChatMessages,
  fetchAdminOverview,
  fetchAdminStatus,
  fetchAdminUserDetail,
  impersonateUserAccount,
  loginAdminPortal,
  logoutAdminPortal,
  updateProject,
} from "../api";
import { getTechStyle } from "../techColors";
import { AvatarBadge } from "./AvatarBadge";
import { HighlightedCode } from "./HighlightedCode";
import type {
  AdminOverviewResponse,
  AdminUserDetailResponse,
  ChatMessagesResponse,
  LanguageSpec,
  Project,
  ProjectVisibility,
  PublicAccessMode,
  UserProfile,
} from "../types";
import { LanguageLogo } from "./LanguageLogo";

interface AdminPortalViewProps {
  languages: LanguageSpec[];
  onOpenProjectAsAdmin: (project: Project) => void;
  onAccessUserAccount: (profile: UserProfile) => void;
  onExitAdmin: () => void;
}

export function AdminPortalView({
  languages,
  onOpenProjectAsAdmin,
  onAccessUserAccount,
  onExitAdmin,
}: AdminPortalViewProps) {
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [authenticated, setAuthenticated] = useState(false);
  const [passwordInput, setPasswordInput] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);
  const [loggingIn, setLoggingIn] = useState(false);

  const [overview, setOverview] = useState<AdminOverviewResponse | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null);
  const [userDetail, setUserDetail] = useState<AdminUserDetailResponse | null>(null);
  const [detailTab, setDetailTab] = useState<"projects" | "chats" | "friends">("projects");
  const [selectedChat, setSelectedChat] = useState<ChatMessagesResponse | null>(null);
  const [portalError, setPortalError] = useState<string | null>(null);
  const [portalBanner, setPortalBanner] = useState<string | null>(null);

  const [showChangePw, setShowChangePw] = useState(false);
  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");
  const [savingPw, setSavingPw] = useState(false);
  const [confirmDeleteUser, setConfirmDeleteUser] = useState(false);

  const loadOverview = useCallback(async () => {
    try {
      const data = await fetchAdminOverview();
      setOverview(data);
      setSelectedUserId((prev) => prev ?? data.users[0]?.id ?? null);
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : "Could not load admin overview.");
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    void fetchAdminStatus()
      .then((ok) => {
        if (cancelled) return;
        setAuthenticated(ok);
        if (ok) {
          void loadOverview();
        }
      })
      .catch(() => {
        if (!cancelled) setAuthenticated(false);
      })
      .finally(() => {
        if (!cancelled) setCheckingAuth(false);
      });
    return () => {
      cancelled = true;
    };
  }, [loadOverview]);

  useEffect(() => {
    if (!authenticated || !selectedUserId) {
      setUserDetail(null);
      return;
    }
    setConfirmDeleteUser(false);
    setSelectedChat(null);
    let cancelled = false;
    void fetchAdminUserDetail(selectedUserId)
      .then((detail) => {
        if (!cancelled) setUserDetail(detail);
      })
      .catch((err) => {
        if (!cancelled) {
          setPortalError(err instanceof Error ? err.message : "Could not inspect user.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [authenticated, selectedUserId]);

  const handleUnlock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!passwordInput.trim() || loggingIn) return;
    setLoggingIn(true);
    setAuthError(null);
    try {
      const ok = await loginAdminPortal(passwordInput);
      if (ok) {
        setAuthenticated(true);
        setPasswordInput("");
        await loadOverview();
      }
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Incorrect admin password.");
    } finally {
      setLoggingIn(false);
    }
  };

  const handleLockAndExit = async () => {
    await logoutAdminPortal().catch(() => undefined);
    setAuthenticated(false);
    setOverview(null);
    setUserDetail(null);
    onExitAdmin();
  };

  const handleImpersonate = async (userId: string) => {
    setPortalError(null);
    try {
      const state = await impersonateUserAccount(userId);
      if (state.active_profile) {
        onAccessUserAccount(state.active_profile);
      }
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : "Could not access user account.");
    }
  };

  const handleAdminDeleteProject = async (projectId: string) => {
    try {
      await deleteProject(projectId);
      if (selectedUserId) {
        const refreshed = await fetchAdminUserDetail(selectedUserId);
        setUserDetail(refreshed);
      }
      await loadOverview();
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : "Could not delete project.");
    }
  };

  const handleAdminProjectVisibility = async (
    projectId: string,
    visibility: ProjectVisibility,
    publicAccess: PublicAccessMode
  ) => {
    try {
      const res = await updateProject(projectId, { visibility, public_access: publicAccess });
      setUserDetail((prev) =>
        prev
          ? {
              ...prev,
              projects: prev.projects.map((p) => (p.id === projectId ? res : p)),
            }
          : prev
      );
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : "Could not update project.");
    }
  };

  const handleDeleteUser = async (userId: string) => {
    try {
      await adminDeleteUserAccount(userId);
      setConfirmDeleteUser(false);
      setSelectedUserId(null);
      setUserDetail(null);
      setPortalBanner("User account removed.");
      setTimeout(() => setPortalBanner(null), 2500);
      await loadOverview();
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : "Could not delete user.");
    }
  };

  const handleInspectChat = async (roomId: string) => {
    setPortalError(null);
    try {
      const res = await fetchAdminChatMessages(roomId);
      setSelectedChat(res);
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : "Could not load chat messages.");
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newPw.trim().length < 4) {
      setPortalError("New admin password must be at least 4 characters.");
      return;
    }
    if (newPw !== confirmPw) {
      setPortalError("New password and confirmation do not match.");
      return;
    }
    setSavingPw(true);
    setPortalError(null);
    try {
      const res = await changeAdminPasswordApi({
        current_password: currentPw,
        new_password: newPw.trim(),
      });
      setPortalBanner(res.message);
      setCurrentPw("");
      setNewPw("");
      setConfirmPw("");
      setShowChangePw(false);
      setTimeout(() => setPortalBanner(null), 3000);
    } catch (err) {
      setPortalError(err instanceof Error ? err.message : "Failed to update admin password.");
    } finally {
      setSavingPw(false);
    }
  };

  const filteredUsers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const list = overview?.users ?? [];
    if (!q) return list;
    return list.filter(
      (u) =>
        u.name.toLowerCase().includes(q) ||
        u.username.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q)
    );
  }, [overview, searchQuery]);

  if (checkingAuth) {
    return (
      <main className="welcome-container">
        <section className="welcome-card forgot-password-card">
          <div className="empty-state">Verifying portal session...</div>
        </section>
      </main>
    );
  }

  if (!authenticated) {
    return (
      <main className="welcome-container">
        <section className="welcome-card forgot-password-card">
          <div className="welcome-emblem-row" style={{ justifyContent: "space-between", width: "100%" }}>
            <button type="button" className="btn" onClick={onExitAdmin}>
              <ArrowLeft size={15} />
              Back
            </button>
            <span className="tech-tag tech-tag-violet">
              <Lock size={13} />
              Admin Gate
            </span>
          </div>

          <div className="forgot-icon-wrap" aria-hidden="true">
            <ShieldCheck size={28} color="var(--accent-violet)" />
          </div>

          <h1 className="forgot-title">Developer &amp; Mentor Access</h1>
          <p className="forgot-subtitle">
            Enter the administrator password to open the oversight portal.
          </p>

          {authError && (
            <div className="profile-error" style={{ width: "100%", textAlign: "left" }}>
              {authError}
            </div>
          )}

          <form className="forgot-form" onSubmit={(e) => void handleUnlock(e)}>
            <label className="form-field" style={{ textAlign: "left" }}>
              <span>Admin Password *</span>
              <input
                type="password"
                value={passwordInput}
                onChange={(e) => setPasswordInput(e.target.value)}
                placeholder="Enter admin password..."
                autoFocus
                required
              />
            </label>
            <button
              type="submit"
              className="btn btn-primary forgot-submit-btn"
              disabled={!passwordInput.trim() || loggingIn}
            >
              <ShieldCheck size={16} />
              {loggingIn ? "Verifying..." : "Unlock Admin Portal"}
            </button>
          </form>
        </section>
      </main>
    );
  }

  return (
    <main className="projects-container">
      <div className="projects-header">
        <div>
          <span className="tech-tag tech-tag-violet" style={{ marginBottom: 8 }}>
            <ShieldCheck size={13} />
            Secret Developer &amp; Mentor Portal
          </span>
          <h1 className="projects-title" style={{ marginTop: 6 }}>
            Admin Control Center
          </h1>
          <p style={{ margin: "4px 0 0", color: "var(--text-secondary)", fontSize: "0.9rem" }}>
            Inspect every account, edit or run any private/public project, review chats, or access any user&apos;s workspace.
          </p>
        </div>

        <div className="toolbar-group">
          <button
            type="button"
            className="btn"
            onClick={() => {
              setPortalError(null);
              setShowChangePw((prev) => !prev);
            }}
          >
            <KeyRound size={15} />
            Change Admin Password
          </button>
          <button type="button" className="btn btn-danger" onClick={() => void handleLockAndExit()}>
            <Lock size={15} />
            Lock &amp; Exit
          </button>
        </div>
      </div>

      {portalBanner && (
        <div className="lib-status-ok" style={{ marginBottom: 14 }}>
          <Check size={14} style={{ marginRight: 6 }} />
          {portalBanner}
        </div>
      )}
      {portalError && (
        <div className="profile-error" style={{ marginBottom: 14 }}>
          {portalError}
        </div>
      )}

      {showChangePw && (
        <section className="admin-pw-panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong>Update Admin Portal Password</strong>
            <button
              type="button"
              className="arrow-nav-btn"
              onClick={() => setShowChangePw(false)}
              aria-label="Close password form"
            >
              <X size={15} />
            </button>
          </div>
          <form className="admin-pw-form" onSubmit={(e) => void handleChangePassword(e)}>
            <input
              type="password"
              value={currentPw}
              onChange={(e) => setCurrentPw(e.target.value)}
              placeholder="Current admin password"
              required
            />
            <input
              type="password"
              value={newPw}
              onChange={(e) => setNewPw(e.target.value)}
              placeholder="New password (min 4 chars)"
              required
            />
            <input
              type="password"
              value={confirmPw}
              onChange={(e) => setConfirmPw(e.target.value)}
              placeholder="Confirm new password"
              required
            />
            <button type="submit" className="btn btn-primary" disabled={savingPw}>
              {savingPw ? "Updating..." : "Save Password"}
            </button>
          </form>
        </section>
      )}

      {overview && (
        <section className="admin-stats-grid" aria-label="Platform metrics">
          <div className="admin-stat-card">
            <span>Registered Accounts</span>
            <strong>{overview.stats.total_users}</strong>
          </div>
          <div className="admin-stat-card">
            <span>Total Saved Projects</span>
            <strong>{overview.stats.total_projects}</strong>
          </div>
          <div className="admin-stat-card">
            <span>Chat Rooms (DM &amp; Group)</span>
            <strong>{overview.stats.total_chat_rooms}</strong>
          </div>
          <div className="admin-stat-card">
            <span>Total Chat Messages</span>
            <strong>{overview.stats.total_messages}</strong>
          </div>
        </section>
      )}

      <div className="admin-workspace-grid">
        <aside className="admin-users-sidebar">
          <div className="search-box" style={{ maxWidth: "none" }}>
            <Search size={15} color="var(--text-muted)" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter users by name, @username, email..."
            />
          </div>

          <div className="admin-users-list">
            {filteredUsers.length === 0 ? (
              <div className="empty-state" style={{ padding: 20 }}>
                No user accounts found.
              </div>
            ) : (
              filteredUsers.map((u) => {
                const active = selectedUserId === u.id;
                return (
                  <button
                    key={u.id}
                    type="button"
                    className={`admin-user-item ${active ? "active" : ""}`}
                    onClick={() => setSelectedUserId(u.id)}
                  >
                    <AvatarBadge
                      name={u.name}
                      avatarColor={u.avatar_color}
                      avatarImage={u.avatar_image}
                      className="user-avatar-sm"
                    />
                    <div className="admin-user-meta">
                      <strong>{u.name}</strong>
                      <span>@{u.username}{u.email ? ` • ${u.email}` : ""}</span>
                      <div className="admin-user-pw-line">
                        <KeyRound size={11} />
                        <span>Password:</span>
                        <code>{u.passkey ? u.passkey : "Will sync on next login"}</code>
                      </div>
                      <div className="admin-user-counts">
                        <span>{u.project_count} proj</span>
                        <span>{u.friend_count} friends</span>
                        <span>{u.chat_count} chats</span>
                      </div>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        <section className="admin-detail-pane">
          {!userDetail ? (
            <div className="empty-state">
              Select an account on the left to inspect all projects, workspace drafts, friends, and chats.
            </div>
          ) : (
            <>
              <div className="admin-detail-header">
                <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
                  <AvatarBadge
                    name={userDetail.profile.name}
                    avatarColor={userDetail.profile.avatar_color}
                    avatarImage={userDetail.profile.avatar_image}
                    className="profile-avatar-lg"
                  />
                  <div>
                    <h2 style={{ margin: 0, fontSize: "1.2rem" }}>{userDetail.profile.name}</h2>
                    <div style={{ color: "var(--accent-cyan)", fontFamily: "var(--font-mono)", fontSize: "0.85rem" }}>
                      @{userDetail.profile.username}
                      {userDetail.profile.email ? ` • ${userDetail.profile.email}` : ""}
                    </div>
                    <div className="admin-detail-password-pill">
                      <KeyRound size={13} color="#fbbf24" />
                      <span>Password:</span>
                      <code>
                        {userDetail.profile.passkey
                          ? userDetail.profile.passkey
                          : "Legacy account — captured on next login or reset"}
                      </code>
                      {userDetail.profile.passkey && (
                        <button
                          type="button"
                          className="console-action-btn"
                          onClick={() => {
                            void navigator.clipboard
                              ?.writeText(userDetail.profile.passkey || "")
                              .catch(() => undefined);
                          }}
                          title="Copy user password"
                        >
                          <Copy size={12} />
                          Copy
                        </button>
                      )}
                    </div>
                  </div>
                </div>

                <div className="toolbar-group">
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void handleImpersonate(userDetail.profile.id)}
                  >
                    <LogIn size={15} />
                    Access Account Directly
                  </button>
                  {confirmDeleteUser ? (
                    <>
                      <button
                        type="button"
                        className="btn btn-danger"
                        onClick={() => void handleDeleteUser(userDetail.profile.id)}
                      >
                        Confirm Delete
                      </button>
                      <button
                        type="button"
                        className="btn"
                        onClick={() => setConfirmDeleteUser(false)}
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      className="btn btn-danger"
                      onClick={() => setConfirmDeleteUser(true)}
                    >
                      <Trash2 size={15} />
                      Delete Account
                    </button>
                  )}
                </div>
              </div>

              <div className="friends-subtabs" style={{ marginBottom: 14 }}>
                <button
                  type="button"
                  className={`nav-pill ${detailTab === "projects" ? "active" : ""}`}
                  onClick={() => setDetailTab("projects")}
                >
                  <FolderGit2 size={14} />
                  Projects &amp; Drafts ({userDetail.projects.length})
                </button>
                <button
                  type="button"
                  className={`nav-pill ${detailTab === "chats" ? "active" : ""}`}
                  onClick={() => setDetailTab("chats")}
                >
                  <MessageSquare size={14} />
                  Chats ({userDetail.chats.length})
                </button>
                <button
                  type="button"
                  className={`nav-pill ${detailTab === "friends" ? "active" : ""}`}
                  onClick={() => setDetailTab("friends")}
                >
                  <Users size={14} />
                  Friends ({userDetail.friends_state.friends.length})
                </button>
              </div>

              {detailTab === "projects" && (
                <div className="admin-section-stack">
                  {userDetail.workspace && userDetail.workspace.draft_code && (
                    <div className="admin-draft-card">
                      <div className="admin-draft-head">
                        <span className="tech-tag tech-tag-cyan">
                          Live Cloud Draft • {userDetail.workspace.draft_language}
                        </span>
                        <strong>{userDetail.workspace.draft_title || "Untitled Draft"}</strong>
                      </div>
                      <HighlightedCode
                        className="admin-code-preview"
                        language={userDetail.workspace.draft_language || "python"}
                        code={userDetail.workspace.draft_code}
                      />
                    </div>
                  )}

                  {userDetail.projects.length === 0 ? (
                    <div className="empty-state">This user has no saved projects yet.</div>
                  ) : (
                    <div className="projects-grid">
                      {userDetail.projects.map((proj) => {
                        const lang = languages.find((l) => l.id === proj.language);
                        const style = getTechStyle(proj.language);
                        return (
                          <article key={proj.id} className="project-card">
                            <div className="project-card-top">
                              <span
                                className="mini-tag"
                                style={{
                                  display: "inline-flex",
                                  alignItems: "center",
                                  gap: 6,
                                  color: style.accent,
                                  borderColor: style.border,
                                  background: style.bg,
                                }}
                              >
                                <LanguageLogo languageId={proj.language} size={14} />
                                {lang?.name ?? proj.language}
                              </span>
                              <select
                                className="lang-select"
                                value={
                                  proj.visibility === "private"
                                    ? "private"
                                    : `public-${proj.public_access}`
                                }
                                onChange={(e) => {
                                  const v = e.target.value;
                                  if (v === "private") {
                                    void handleAdminProjectVisibility(proj.id, "private", "view");
                                  } else if (v === "public-view") {
                                    void handleAdminProjectVisibility(proj.id, "public", "view");
                                  } else {
                                    void handleAdminProjectVisibility(proj.id, "public", "edit");
                                  }
                                }}
                                aria-label={`Visibility for ${proj.title}`}
                              >
                                <option value="private">Private</option>
                                <option value="public-view">Public — View</option>
                                <option value="public-edit">Public — Edit</option>
                              </select>
                            </div>
                            <div className="project-name">{proj.title}</div>
                            <HighlightedCode
                              className="admin-code-preview"
                              language={lang?.monaco_id ?? proj.language}
                              code={proj.code.slice(0, 240)}
                            />
                            <div className="project-card-actions">
                              <button
                                type="button"
                                className="btn btn-primary"
                                onClick={() => onOpenProjectAsAdmin(proj)}
                              >
                                <Code2 size={14} />
                                Open &amp; Edit
                              </button>
                              <button
                                type="button"
                                className="btn btn-danger"
                                onClick={() => void handleAdminDeleteProject(proj.id)}
                              >
                                <Trash2 size={14} />
                                Delete
                              </button>
                            </div>
                          </article>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}

              {detailTab === "chats" && (
                <div className="admin-chats-grid">
                  <div className="admin-chats-list">
                    {userDetail.chats.length === 0 ? (
                      <div className="empty-state">No direct or group chats for this user.</div>
                    ) : (
                      userDetail.chats.map((room) => (
                        <button
                          key={room.id}
                          type="button"
                          className={`chat-room-item ${selectedChat?.room.id === room.id ? "active" : ""}`}
                          onClick={() => void handleInspectChat(room.id)}
                        >
                          <div className="chat-room-top">
                            <strong>{room.name}</strong>
                            <span className="chat-room-kind">
                              {room.is_group ? "Group" : "Direct"}
                            </span>
                          </div>
                          <div className="chat-room-preview">
                            {room.last_message
                              ? `@${room.last_message.sender_username}: ${room.last_message.content}`
                              : "No messages yet"}
                          </div>
                        </button>
                      ))
                    )}
                  </div>

                  <div className="admin-chat-log">
                    {!selectedChat ? (
                      <div className="empty-state">Select any chat to read full conversation history.</div>
                    ) : selectedChat.messages.length === 0 ? (
                      <div className="empty-state">No messages in {selectedChat.room.name}.</div>
                    ) : (
                      <div className="chat-messages-scroll" style={{ maxHeight: 380 }}>
                        {selectedChat.messages.map((m) => (
                          <div key={m.id} className="chat-bubble">
                            <div className="chat-bubble-sender" style={{ color: m.sender_color }}>
                              {m.sender_name} (@{m.sender_username})
                            </div>
                            <div className="chat-bubble-text">{m.content}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}

              {detailTab === "friends" && (
                <div className="admin-friends-cols">
                  <div>
                    <h4 style={{ margin: "0 0 8px" }}>
                      Friends ({userDetail.friends_state.friends.length})
                    </h4>
                    {userDetail.friends_state.friends.map((f) => (
                      <div key={f.id} className="admin-mini-person">
                        <strong>{f.name}</strong>
                        <span>@{f.username}</span>
                      </div>
                    ))}
                  </div>
                  <div>
                    <h4 style={{ margin: "0 0 8px" }}>
                      Incoming Requests ({userDetail.friends_state.requests.length})
                    </h4>
                    {userDetail.friends_state.requests.map((r) => (
                      <div key={r.request_id} className="admin-mini-person">
                        <strong>{r.user.name}</strong>
                        <span>@{r.user.username}</span>
                      </div>
                    ))}
                  </div>
                  <div>
                    <h4 style={{ margin: "0 0 8px" }}>
                      Sent Requests ({userDetail.friends_state.requested.length})
                    </h4>
                    {userDetail.friends_state.requested.map((r) => (
                      <div key={r.request_id} className="admin-mini-person">
                        <strong>{r.user.name}</strong>
                        <span>@{r.user.username}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </main>
  );
}
