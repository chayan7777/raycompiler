import { useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  LayoutDashboard,
  Moon,
  Sun,
  User,
} from "lucide-react";
import rayLogo from "./assets/ray-logo.png";
import {
  ApiError,
  deleteProject,
  fetchAccountWorkspace,
  fetchLanguages,
  fetchNotificationsSummary,
  fetchProfileState,
  fetchProjects,
  logoutProfile,
  saveAccountWorkspace,
  switchProfileSession,
  updateProject,
} from "./api";
import { AdminPortalView } from "./components/AdminPortalView";
import { AvatarBadge } from "./components/AvatarBadge";
import { EditorWorkspace } from "./components/EditorWorkspace";
import { ForgotPasswordView } from "./components/ForgotPasswordView";
import { LandingView } from "./components/LandingView";
import { ProfileModal } from "./components/ProfileModal";
import { LanguageSelectStep, ProjectNameStep } from "./components/ProjectSetupView";
import { ProjectsView } from "./components/ProjectsView";
import { FriendDetailView, UserDashboardView } from "./components/UserDashboardView";
import { AuthChoiceView, WelcomeView } from "./components/WelcomeFlow";
import { syncMonacoTheme } from "./monacoSetup";
import type {
  AppView,
  CloudWorkspaceState,
  LanguageSpec,
  NotificationsSummary,
  ProfileState,
  Project,
  ProjectVisibility,
  PublicAccessMode,
  SavedAccountEntry,
  ThemeMode,
} from "./types";
import {
  loadSavedAccounts,
  removeSavedAccount,
  syncSavedAccountMetadata,
  upsertSavedAccount,
} from "./utils/savedAccounts";

interface NavEntry {
  view: AppView;
  projectId: string | null;
  languageId: string;
  projectTitle?: string;
  friendId?: string;
}

const WELCOME_SEEN_KEY = "ray-compiler-welcome-seen";
const ACCOUNT_ESTABLISHED_KEY = "ray-compiler-account-established";

function hasSeenWelcome(): boolean {
  try {
    return localStorage.getItem(WELCOME_SEEN_KEY) === "true";
  } catch {
    return false;
  }
}

function markWelcomeSeen(): void {
  try {
    localStorage.setItem(WELCOME_SEEN_KEY, "true");
  } catch {
    // Ignore storage failures in restricted contexts.
  }
}

function hasEstablishedAccount(): boolean {
  try {
    return localStorage.getItem(ACCOUNT_ESTABLISHED_KEY) === "true";
  } catch {
    return false;
  }
}

function markAccountEstablished(): void {
  try {
    localStorage.setItem(ACCOUNT_ESTABLISHED_KEY, "true");
  } catch {
    // Ignore storage failures in restricted contexts.
  }
}

export function App() {
  const [history, setHistory] = useState<NavEntry[]>(() => [
    {
      view: hasSeenWelcome() || hasEstablishedAccount() ? "landing" : "welcome",
      projectId: null,
      languageId: "python",
    },
  ]);
  const [historyIndex, setHistoryIndex] = useState(0);
  const [transitionDir, setTransitionDir] = useState<"fade" | "forward" | "backward">("fade");
  const [languages, setLanguages] = useState<LanguageSpec[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [initialLanguageId, setInitialLanguageId] = useState("python");
  const [draftProjectTitle, setDraftProjectTitle] = useState("");
  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [cloudWorkspace, setCloudWorkspace] = useState<CloudWorkspaceState | null>(null);
  const [resumingCloudDraft, setResumingCloudDraft] = useState<CloudWorkspaceState | null>(null);
  const [profileState, setProfileState] = useState<ProfileState>({
    active_profile: null,
  });
  const [notifications, setNotifications] = useState<NotificationsSummary>({
    incoming_friend_requests: 0,
    unread_messages: 0,
    total: 0,
    has_notifications: false,
  });
  const [savedAccounts, setSavedAccounts] = useState<SavedAccountEntry[]>(() =>
    loadSavedAccounts()
  );
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const [profileModalMode, setProfileModalMode] = useState<
    "choose" | "create" | "login" | "switch"
  >("choose");
  const [advanceToLandingAfterAuth, setAdvanceToLandingAfterAuth] = useState(false);
  const [theme, setTheme] = useState<ThemeMode>(() => {
    try {
      const saved = localStorage.getItem("ray-compiler-theme");
      return saved === "light" ? "light" : "dark";
    } catch {
      return "dark";
    }
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    syncMonacoTheme(theme);
    try {
      localStorage.setItem("ray-compiler-theme", theme);
    } catch {
      // Ignore storage failures in restricted contexts.
    }
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => {
      const next = prev === "dark" ? "light" : "dark";
      if (profileState.active_profile) {
        void saveAccountWorkspace({ theme: next }).catch(() => undefined);
      }
      return next;
    });
  };

  const currentEntry = history[historyIndex];
  const view = currentEntry.view;

  const refreshProjects = useCallback(async () => {
    try {
      const saved = await fetchProjects();
      setProjects(saved);
    } catch {
      // Keep current projects on transient error.
    }
  }, []);

  const refreshNotifications = useCallback(async () => {
    if (!profileState.active_profile) {
      setNotifications({
        incoming_friend_requests: 0,
        unread_messages: 0,
        total: 0,
        has_notifications: false,
      });
      return;
    }
    try {
      const summary = await fetchNotificationsSummary();
      setNotifications(summary);
    } catch {
      // Ignore transient notification poll error.
    }
  }, [profileState.active_profile]);

  useEffect(() => {
    void refreshNotifications();
    if (!profileState.active_profile) return;
    const interval = window.setInterval(() => {
      void refreshNotifications();
    }, 4000);
    const onFocus = () => void refreshNotifications();
    window.addEventListener("focus", onFocus);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("focus", onFocus);
    };
  }, [profileState.active_profile, refreshNotifications]);

  const loadWorkspaceData = useCallback(async () => {
    setLoadingProjects(true);
    try {
      const [langs, saved, profState] = await Promise.all([
        fetchLanguages(),
        fetchProjects(),
        fetchProfileState().catch(() => ({ active_profile: null })),
      ]);
      setLanguages(langs);
      setProjects(saved);
      setProfileState(profState);
      if (profState.active_profile) {
        setSavedAccounts(
          profState.session_token
            ? upsertSavedAccount(profState.active_profile, profState.session_token)
            : syncSavedAccountMetadata(profState.active_profile)
        );
        const ws = await fetchAccountWorkspace().catch(() => null);
        setCloudWorkspace(ws);
        if (ws?.theme) {
          setTheme(ws.theme);
        }
      } else {
        setCloudWorkspace(null);
      }
      if (profState.active_profile?.preferred_language) {
        setInitialLanguageId(profState.active_profile.preferred_language);
      }
      if (profState.active_profile) {
        markWelcomeSeen();
        markAccountEstablished();
        setHistory((prev) => {
          const filtered = prev.map((entry) =>
            entry.view === "welcome" || entry.view === "auth-choice"
              ? { ...entry, view: "landing" as AppView }
              : entry
          );
          return filtered;
        });
      }
    } catch {
      // Keep current state if initial fetch fails.
    } finally {
      setLoadingProjects(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData]);

  const navigateTo = useCallback(
    (next: NavEntry, projectObj: Project | null = null) => {
      const accountKnown = Boolean(profileState.active_profile) || hasEstablishedAccount();
      const guardedNext: NavEntry =
        (next.view === "welcome" && (hasSeenWelcome() || accountKnown)) ||
        (next.view === "auth-choice" && accountKnown)
          ? { ...next, view: "landing" }
          : next;

      setActiveProject(projectObj);
      setInitialLanguageId(guardedNext.languageId);
      setDraftProjectTitle(guardedNext.projectTitle ?? "");

      const cur = history[historyIndex];
      if (
        cur.view === guardedNext.view &&
        cur.projectId === guardedNext.projectId &&
        cur.languageId === guardedNext.languageId &&
        (cur.projectTitle ?? "") === (guardedNext.projectTitle ?? "") &&
        (cur.friendId ?? "") === (guardedNext.friendId ?? "")
      ) {
        return;
      }

      const nextHistory = [...history.slice(0, historyIndex + 1), guardedNext];
      setTransitionDir("forward");
      setHistory(nextHistory);
      setHistoryIndex(nextHistory.length - 1);
    },
    [history, historyIndex, profileState.active_profile]
  );

  const canGoBack = historyIndex > 0;
  const canGoForward = historyIndex < history.length - 1;

  const applyEntryState = useCallback(
    (entry: NavEntry) => {
      setInitialLanguageId(entry.languageId);
      setDraftProjectTitle(entry.projectTitle ?? "");
      if (entry.projectId) {
        const found = projects.find((p) => p.id === entry.projectId) ?? null;
        setActiveProject(found);
      } else {
        setActiveProject(null);
      }
    },
    [projects]
  );

  const handleGoBack = () => {
    if (!canGoBack) return;
    const targetIdx = historyIndex - 1;
    setTransitionDir("backward");
    setHistoryIndex(targetIdx);
    applyEntryState(history[targetIdx]);
  };

  const handleGoForward = () => {
    if (!canGoForward) return;
    const targetIdx = historyIndex + 1;
    setTransitionDir("forward");
    setHistoryIndex(targetIdx);
    applyEntryState(history[targetIdx]);
  };

  const handleStartCoding = (languageId?: string) => {
    setResumingCloudDraft(null);
    if (languageId) {
      navigateTo({ view: "setup-name", projectId: null, languageId }, null);
    } else {
      navigateTo({ view: "setup-language", projectId: null, languageId: initialLanguageId }, null);
    }
  };

  const handleSelectSetupLanguage = (languageId: string) => {
    setResumingCloudDraft(null);
    navigateTo({ view: "setup-name", projectId: null, languageId }, null);
  };

  const handleConfirmProjectName = (projectName: string) => {
    setResumingCloudDraft(null);
    navigateTo(
      {
        view: "editor",
        projectId: null,
        languageId: initialLanguageId,
        projectTitle: projectName,
      },
      null
    );
  };

  const handleOpenProject = (project: Project) => {
    setResumingCloudDraft(null);
    navigateTo(
      { view: "editor", projectId: project.id, languageId: project.language },
      project
    );
  };

  const handleResumeCloudWork = () => {
    if (!cloudWorkspace) return;
    if (cloudWorkspace.active_project_id) {
      const found = projects.find((p) => p.id === cloudWorkspace.active_project_id) ?? null;
      if (found) {
        handleOpenProject(found);
        return;
      }
    }
    setResumingCloudDraft(cloudWorkspace);
    navigateTo(
      {
        view: "editor",
        projectId: null,
        languageId: cloudWorkspace.draft_language || initialLanguageId,
        projectTitle: cloudWorkspace.draft_title,
      },
      null
    );
  };

  const handleGoWelcome = () => {
    if (hasSeenWelcome() || profileState.active_profile || hasEstablishedAccount()) {
      handleGoLanding();
      return;
    }
    navigateTo({ view: "welcome", projectId: null, languageId: initialLanguageId }, null);
  };

  const handleGoAuthChoice = () => {
    markWelcomeSeen();
    if (profileState.active_profile || hasEstablishedAccount()) {
      navigateTo({ view: "landing", projectId: null, languageId: initialLanguageId }, null);
      return;
    }
    navigateTo({ view: "auth-choice", projectId: null, languageId: initialLanguageId }, null);
  };

  useEffect(() => {
    if (view === "welcome") {
      // Mark welcome as seen on initial presentation so it only shows on the first visit.
      markWelcomeSeen();
    }
  }, [view]);

  const handleGoLanding = () => {
    markWelcomeSeen();
    navigateTo({ view: "landing", projectId: null, languageId: initialLanguageId }, null);
  };

  const handleGoForgotPassword = () => {
    navigateTo({ view: "forgot-password", projectId: null, languageId: initialLanguageId }, null);
  };

  const handleGoAdminPortal = useCallback(() => {
    navigateTo({ view: "admin-portal", projectId: null, languageId: initialLanguageId }, null);
  }, [initialLanguageId, navigateTo]);

  useEffect(() => {
    const onSecretAdminShortcut = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.shiftKey && event.key.toLowerCase() === "a") {
        event.preventDefault();
        event.stopPropagation();
        handleGoAdminPortal();
      }
    };
    window.addEventListener("keydown", onSecretAdminShortcut, true);
    return () => window.removeEventListener("keydown", onSecretAdminShortcut, true);
  }, [handleGoAdminPortal]);

  const handleContinueWithoutAccount = async () => {
    if (profileState.active_profile) {
      const next = await logoutProfile().catch(() => ({ active_profile: null }));
      setProfileState(next);
      void refreshProjects();
    }
    handleGoLanding();
  };

  const handleGoProjects = () => {
    navigateTo({ view: "projects", projectId: null, languageId: initialLanguageId }, null);
  };

  const handleGoDashboard = () => {
    navigateTo({ view: "dashboard", projectId: null, languageId: initialLanguageId }, null);
  };

  const handleOpenFriendDetail = (friendId: string) => {
    navigateTo(
      { view: "friend-detail", projectId: null, languageId: initialLanguageId, friendId },
      null
    );
  };

  const handleProjectSaved = (saved: Project) => {
    setActiveProject(saved);
    setHistory((prev) =>
      prev.map((entry, idx) =>
        idx === historyIndex
          ? { ...entry, projectId: saved.id, languageId: saved.language }
          : entry
      )
    );
    if (saved.is_owner !== false) {
      setProjects((prev) => {
        const others = prev.filter((item) => item.id !== saved.id);
        return [saved, ...others];
      });
    }
  };

  const handleUpdateProjectVisibility = async (
    projectId: string,
    visibility: ProjectVisibility,
    publicAccess: PublicAccessMode
  ) => {
    const updated = await updateProject(projectId, {
      visibility,
      public_access: publicAccess,
    });
    setProjects((prev) => prev.map((item) => (item.id === projectId ? updated : item)));
    if (activeProject?.id === projectId) {
      setActiveProject(updated);
    }
  };

  const handleDeleteProject = async (projectId: string) => {
    await deleteProject(projectId);
    setProjects((prev) => prev.filter((item) => item.id !== projectId));
    if (activeProject?.id === projectId) {
      setActiveProject(null);
    }
  };

  const activeProfile = profileState.active_profile;
  const hideAuthChoice = Boolean(activeProfile) || hasEstablishedAccount();
  const effectiveView: AppView =
    view === "auth-choice" && hideAuthChoice ? "landing" : view;
  const pageTransitionKey = `${effectiveView}:${currentEntry.projectId ?? ""}:${currentEntry.friendId ?? ""}`;
  const showNavArrows =
    effectiveView !== "welcome" && effectiveView !== "auth-choice" && effectiveView !== "landing";

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-left">
          <button
            type="button"
            className="brand-btn"
            onClick={hasSeenWelcome() ? handleGoLanding : handleGoWelcome}
          >
            <div className="brand-logo" aria-hidden="true">
              <img
                src={rayLogo}
                alt="Ray Compiler logo"
                className="brand-logo-img"
              />
            </div>
            <span className="brand-name">Ray Compiler</span>
          </button>

          {showNavArrows && (
            <div className="topbar-nav-arrows" aria-label="Page navigation">
              <button
                type="button"
                className="arrow-nav-btn"
                onClick={handleGoBack}
                disabled={!canGoBack}
                aria-label="Previous page"
                title="Previous page"
              >
                <ArrowLeft size={17} />
              </button>
              <button
                type="button"
                className="arrow-nav-btn"
                onClick={handleGoForward}
                disabled={!canGoForward}
                aria-label="Next page"
                title="Next page"
              >
                <ArrowRight size={17} />
              </button>
            </div>
          )}
        </div>

        <div className="topbar-right-controls">
          <button
            type="button"
            className="arrow-nav-btn theme-toggle-btn"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
            title={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode"}
          >
            {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
          </button>

          <button
            type="button"
            className={`topbar-dashboard-btn ${
              effectiveView === "dashboard" || effectiveView === "friend-detail" ? "active" : ""
            }`}
            onClick={handleGoDashboard}
            aria-label={
              activeProfile
                ? `Open User Dashboard for ${activeProfile.name}`
                : "Open User Dashboard"
            }
            title={
              activeProfile
                ? `User Dashboard • ${activeProfile.name} (@${activeProfile.username})`
                : "Open User Dashboard"
            }
          >
            <LayoutDashboard size={16} color="var(--accent-cyan)" />
            <span>User Dashboard</span>
            {activeProfile && notifications.has_notifications && (
              <span
                className="dropdown-reminder-badge"
                aria-label={`${notifications.total} unread notifications`}
                title={`${notifications.unread_messages} unread message${notifications.unread_messages === 1 ? "" : "s"}, ${notifications.incoming_friend_requests} friend request${notifications.incoming_friend_requests === 1 ? "" : "s"}`}
              >
                <span className="nav-reminder-dot" />
                {notifications.total}
              </span>
            )}
          </button>

          <button
            type="button"
            className="user-profile-btn"
            onClick={() => {
              setProfileModalMode(activeProfile ? "create" : "choose");
              setAdvanceToLandingAfterAuth(false);
              setIsProfileOpen(true);
            }}
            aria-label={
              activeProfile
                ? `Open user profile for ${activeProfile.name}`
                : "Open user profile"
            }
            title={
              activeProfile
                ? `${activeProfile.name} (@${activeProfile.username}) • User Profile`
                : "Create Your Account or Log In"
            }
          >
            {activeProfile ? (
              <AvatarBadge
                name={activeProfile.name}
                avatarColor={activeProfile.avatar_color}
                avatarImage={activeProfile.avatar_image}
                className="user-avatar-sm"
              />
            ) : (
              <span className="user-icon-circle">
                <User size={17} />
              </span>
            )}
          </button>
        </div>
      </header>

      <div
        key={pageTransitionKey}
        className={`page-transition-stage page-transition-${transitionDir}`}
      >
        {effectiveView === "welcome" && (
        <WelcomeView
          languages={languages}
          onStart={handleGoAuthChoice}
        />
      )}

      {effectiveView === "auth-choice" && (
        <AuthChoiceView
          activeProfile={activeProfile}
          onCreateAccount={() => {
            setProfileModalMode("create");
            setAdvanceToLandingAfterAuth(true);
            setIsProfileOpen(true);
          }}
          onSignIn={() => {
            setProfileModalMode("login");
            setAdvanceToLandingAfterAuth(true);
            setIsProfileOpen(true);
          }}
          onContinueWithoutAccount={() => void handleContinueWithoutAccount()}
          onContinueWithProfile={handleGoLanding}
        />
      )}

      {effectiveView === "landing" && (
        <LandingView
          languages={languages}
          projectCount={projects.length}
          activeProfile={activeProfile}
          cloudWorkspace={cloudWorkspace}
          onStartCoding={handleStartCoding}
          onOpenProjects={handleGoProjects}
          onResumeCloudWork={handleResumeCloudWork}
        />
      )}

      {effectiveView === "setup-language" && (
        <LanguageSelectStep
          languages={languages}
          onSelectLanguage={handleSelectSetupLanguage}
          onBackHome={handleGoLanding}
        />
      )}

      {effectiveView === "setup-name" && languages.length > 0 && (
        <ProjectNameStep
          language={
            languages.find((l) => l.id === initialLanguageId) ?? languages[0]
          }
          initialName={draftProjectTitle}
          onConfirmName={handleConfirmProjectName}
          onChangeLanguage={() => handleStartCoding()}
        />
      )}

      {effectiveView === "editor" && languages.length > 0 && (
        <EditorWorkspace
          key={activeProfile?.id ?? "guest"}
          languages={languages}
          initialLanguageId={initialLanguageId}
          initialProjectTitle={draftProjectTitle}
          activeProject={activeProject}
          cloudDraft={resumingCloudDraft}
          isSignedIn={Boolean(activeProfile)}
          theme={theme}
          onProjectSaved={handleProjectSaved}
          onCloudWorkspaceSynced={setCloudWorkspace}
          onBackHome={handleGoLanding}
          onOpenProjects={handleGoProjects}
        />
      )}

      {effectiveView === "projects" && (
        <ProjectsView
          projects={projects}
          languages={languages}
          loading={loadingProjects}
          onOpenProject={handleOpenProject}
          onUpdateVisibility={handleUpdateProjectVisibility}
          onDeleteProject={handleDeleteProject}
          onCreateNew={() => handleStartCoding()}
          onBackHome={handleGoLanding}
        />
      )}

      {effectiveView === "dashboard" && (
        <UserDashboardView
          key={activeProfile?.id ?? "guest"}
          activeProfile={activeProfile}
          projects={projects}
          languages={languages}
          notifications={notifications}
          onNotificationsChanged={() => void refreshNotifications()}
          onOpenProject={handleOpenProject}
          onUpdateVisibility={handleUpdateProjectVisibility}
          onDeleteProject={handleDeleteProject}
          onCreateNew={() => handleStartCoding()}
          onBackHome={handleGoLanding}
          onOpenProfileAuth={() => {
            setProfileModalMode("create");
            setAdvanceToLandingAfterAuth(false);
            setIsProfileOpen(true);
          }}
          onOpenFriendDetail={handleOpenFriendDetail}
        />
      )}

      {effectiveView === "friend-detail" && currentEntry.friendId && (
        <FriendDetailView
          friendId={currentEntry.friendId}
          languages={languages}
          onBack={handleGoDashboard}
          onOpenProject={handleOpenProject}
        />
      )}

      {effectiveView === "forgot-password" && (
        <ForgotPasswordView
          onBackToLogin={() => {
            setProfileModalMode("login");
            setAdvanceToLandingAfterAuth(true);
            setIsProfileOpen(true);
          }}
        />
      )}

      {effectiveView === "admin-portal" && (
        <AdminPortalView
          languages={languages}
          onOpenProjectAsAdmin={handleOpenProject}
          onAccessUserAccount={(profile) => {
            setProfileState({ active_profile: profile });
            void refreshProjects();
            void fetchAccountWorkspace()
              .then((ws) => setCloudWorkspace(ws))
              .catch(() => setCloudWorkspace(null));
            handleGoDashboard();
          }}
          onExitAdmin={handleGoLanding}
        />
      )}
      </div>

      <ProfileModal
        isOpen={isProfileOpen}
        initialAuthMode={profileModalMode}
        languages={languages}
        activeProfile={profileState.active_profile}
        savedAccounts={savedAccounts}
        onOpenForgotPassword={() => {
          setIsProfileOpen(false);
          setAdvanceToLandingAfterAuth(false);
          handleGoForgotPassword();
        }}
        onRemoveSavedAccount={(profileId) => {
          setSavedAccounts(removeSavedAccount(profileId));
        }}
        onSwitchAccount={async (account) => {
          try {
            const nextState = await switchProfileSession(account.session_token);
            const prevId = profileState.active_profile?.id;
            const nextId = nextState.active_profile?.id;
            setProfileState(nextState);
            if (nextState.active_profile) {
              setSavedAccounts(
                upsertSavedAccount(
                  nextState.active_profile,
                  nextState.session_token || account.session_token
                )
              );
              if (nextState.active_profile.preferred_language) {
                setInitialLanguageId(nextState.active_profile.preferred_language);
              }
              markWelcomeSeen();
              markAccountEstablished();
              if (prevId !== nextId) {
                setActiveProject(null);
                setResumingCloudDraft(null);
                setHistory((prev) =>
                  prev.map((entry) =>
                    entry.view === "welcome" || entry.view === "auth-choice"
                      ? { ...entry, view: "landing" as AppView }
                      : entry.view === "friend-detail"
                      ? { ...entry, view: "dashboard" as AppView, friendId: undefined }
                      : entry.view === "editor"
                      ? { ...entry, projectId: null }
                      : entry
                  )
                );
              }
              void fetchAccountWorkspace()
                .then((ws) => {
                  setCloudWorkspace(ws);
                  if (ws?.theme) setTheme(ws.theme);
                })
                .catch(() => setCloudWorkspace(null));
            }
            void refreshProjects();
          } catch (err) {
            if (err instanceof ApiError && err.status === 401) {
              setSavedAccounts(removeSavedAccount(account.id));
            }
            throw err;
          }
        }}
        onClose={() => {
          setIsProfileOpen(false);
          if (advanceToLandingAfterAuth && profileState.active_profile) {
            setAdvanceToLandingAfterAuth(false);
            handleGoLanding();
          }
        }}
        onProfileStateChange={(nextState, reason) => {
          const prevId = profileState.active_profile?.id;
          const nextId = nextState.active_profile?.id;
          setProfileState(nextState);
          if ((reason === "signout" || reason === "delete") && prevId) {
            setSavedAccounts(removeSavedAccount(prevId));
          }
          if (nextState.active_profile) {
            setSavedAccounts(
              nextState.session_token
                ? upsertSavedAccount(nextState.active_profile, nextState.session_token)
                : syncSavedAccountMetadata(nextState.active_profile)
            );
          }
          if (prevId !== nextId) {
            setActiveProject(null);
            setResumingCloudDraft(null);
          }
          if (nextState.active_profile?.preferred_language) {
            setInitialLanguageId(nextState.active_profile.preferred_language);
          }
          if (nextState.active_profile) {
            markWelcomeSeen();
            markAccountEstablished();
            setHistory((prev) =>
              prev.map((entry) =>
                entry.view === "welcome" || entry.view === "auth-choice"
                  ? { ...entry, view: "landing" as AppView }
                  : prevId !== nextId && entry.view === "friend-detail"
                  ? { ...entry, view: "dashboard" as AppView, friendId: undefined }
                  : entry
              )
            );
            void fetchAccountWorkspace()
              .then((ws) => {
                setCloudWorkspace(ws);
                if (ws?.theme) setTheme(ws.theme);
              })
              .catch(() => setCloudWorkspace(null));
          } else {
            setCloudWorkspace(null);
            setResumingCloudDraft(null);
          }
          void refreshProjects();
          if (
            advanceToLandingAfterAuth &&
            nextState.active_profile &&
            !nextState.recovery_code
          ) {
            setAdvanceToLandingAfterAuth(false);
            setIsProfileOpen(false);
            handleGoLanding();
          } else if (
            nextState.active_profile &&
            !nextState.recovery_code &&
            (view === "welcome" || view === "auth-choice")
          ) {
            setIsProfileOpen(false);
            handleGoLanding();
          }
        }}
      />
    </div>
  );
}

export default App;
