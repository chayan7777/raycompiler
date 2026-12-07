import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  Check,
  Code2,
  FolderGit2,
  Home,
  MessageSquare,
  Plus,
  Search,
  UserCheck,
  UserCircle2,
  UserMinus,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import {
  acceptFriendRequest,
  cancelFriendRequest,
  declineFriendRequest,
  fetchFriendDetail,
  fetchFriendsState,
  openDirectChat,
  searchUsersByUsername,
  sendFriendRequest,
  unfriendUser,
} from "../api";
import { getTechStyle } from "../techColors";
import { AvatarBadge } from "./AvatarBadge";
import type {
  FriendDetailResponse,
  FriendsState,
  LanguageSpec,
  NotificationsSummary,
  Project,
  ProjectVisibility,
  PublicAccessMode,
  UserProfile,
  UserSearchResult,
} from "../types";
import { FriendsChatPanel } from "./FriendsChatPanel";
import { ProjectCard } from "./ProjectCard";

interface UserDashboardViewProps {
  activeProfile: UserProfile | null;
  projects: Project[];
  languages: LanguageSpec[];
  notifications?: NotificationsSummary;
  onNotificationsChanged?: () => void;
  onOpenProject: (project: Project) => void;
  onUpdateVisibility: (
    projectId: string,
    visibility: ProjectVisibility,
    publicAccess: PublicAccessMode
  ) => Promise<void>;
  onDeleteProject: (projectId: string) => Promise<void>;
  onCreateNew: () => void;
  onBackHome: () => void;
  onOpenProfileAuth: () => void;
  onOpenFriendDetail: (friendId: string) => void;
}

export function UserDashboardView({
  activeProfile,
  projects,
  languages,
  notifications,
  onNotificationsChanged,
  onOpenProject,
  onUpdateVisibility,
  onDeleteProject,
  onCreateNew,
  onBackHome,
  onOpenProfileAuth,
  onOpenFriendDetail,
}: UserDashboardViewProps) {
  const [tab, setTab] = useState<"projects" | "friends" | "add-friends">("projects");
  const [friendSubTab, setFriendSubTab] = useState<"friends" | "chat" | "requests" | "requested">("friends");
  const [activeChatRoomId, setActiveChatRoomId] = useState<string | null>(null);
  const [friendsState, setFriendsState] = useState<FriendsState>({
    friends: [],
    requests: [],
    requested: [],
  });
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<UserSearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const langMap = useMemo(
    () => Object.fromEntries(languages.map((l) => [l.id, l])),
    [languages]
  );

  const refreshFriends = useCallback(async () => {
    if (!activeProfile) return;
    try {
      const state = await fetchFriendsState();
      setFriendsState(state);
    } catch {
      // Ignore transient errors.
    }
  }, [activeProfile]);

  useEffect(() => {
    void refreshFriends();
    if (!activeProfile) return;
    const interval = window.setInterval(() => {
      void refreshFriends();
    }, 4000);
    return () => window.clearInterval(interval);
  }, [activeProfile, refreshFriends]);

  const handleSearchUsers = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!activeProfile || !searchQuery.trim()) {
      setSearchResults([]);
      return;
    }
    setSearching(true);
    setBanner(null);
    try {
      const found = await searchUsersByUsername(searchQuery.trim());
      setSearchResults(found);
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Search failed.");
    } finally {
      setSearching(false);
    }
  };

  const handleSendAddFriend = async (username: string, targetId: string) => {
    setBusyId(targetId);
    setBanner(null);
    try {
      const res = await sendFriendRequest(username);
      setFriendsState({
        friends: res.friends,
        requests: res.requests,
        requested: res.requested,
      });
      setBanner(res.message);
      await handleSearchUsers();
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Could not send request.");
    } finally {
      setBusyId(null);
    }
  };

  const handleAccept = async (requestId: string) => {
    setBusyId(requestId);
    try {
      const next = await acceptFriendRequest(requestId);
      setFriendsState(next);
      onNotificationsChanged?.();
    } finally {
      setBusyId(null);
    }
  };

  const handleDecline = async (requestId: string) => {
    setBusyId(requestId);
    try {
      const next = await declineFriendRequest(requestId);
      setFriendsState(next);
      onNotificationsChanged?.();
    } finally {
      setBusyId(null);
    }
  };

  const handleCancelOutgoing = async (requestId: string) => {
    setBusyId(requestId);
    try {
      const next = await cancelFriendRequest(requestId);
      setFriendsState(next);
    } finally {
      setBusyId(null);
    }
  };

  const handleUnfriend = async (friendId: string) => {
    setBusyId(friendId);
    try {
      const next = await unfriendUser(friendId);
      setFriendsState(next);
    } finally {
      setBusyId(null);
    }
  };

  const handleOpenFriendChat = async (friendId: string) => {
    setBusyId(friendId);
    try {
      const res = await openDirectChat(friendId);
      setActiveChatRoomId(res.room.id);
      setTab("friends");
      setFriendSubTab("chat");
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Could not open chat.");
    } finally {
      setBusyId(null);
    }
  };

  if (!activeProfile) {
    return (
      <main className="projects-container">
        <div className="empty-state">
          <Users size={40} color="var(--accent-cyan)" style={{ marginBottom: 12 }} />
          <h2 style={{ margin: "0 0 8px" }}>Sign in to open your User Dashboard</h2>
          <p style={{ margin: "0 0 20px", color: "var(--text-secondary)" }}>
            Create a profile with a unique username &amp; passkey (or sign in) to manage your
            projects, add friends, and share public code.
          </p>
          <div style={{ display: "flex", justifyContent: "center", gap: 10 }}>
            <button type="button" className="btn" onClick={onBackHome}>
              <Home size={15} />
              Home
            </button>
            <button type="button" className="btn btn-primary" onClick={onOpenProfileAuth}>
              <UserPlus size={15} />
              Create Profile / Sign In
            </button>
          </div>
        </div>
      </main>
    );
  }

  return (
    <main className="projects-container">
      <div className="projects-header">
        <div>
          <h1 className="projects-title">User Dashboard</h1>
          <p className="projects-subtitle">
            Signed in as <strong>{activeProfile.name}</strong>{" "}
            <span style={{ color: "var(--accent-cyan)", fontFamily: "var(--font-mono)" }}>
              @{activeProfile.username}
            </span>
          </p>
        </div>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button type="button" className="btn" onClick={onOpenProfileAuth}>
            <UserCircle2 size={15} color="var(--accent-violet)" />
            User Profile
          </button>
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

      <div className="dashboard-tabs">
        <button
          type="button"
          className={`nav-pill ${tab === "projects" ? "active" : ""}`}
          onClick={() => setTab("projects")}
        >
          <FolderGit2 size={15} />
          My Projects ({projects.length})
        </button>
        <button
          type="button"
          className={`nav-pill ${tab === "friends" ? "active" : ""}`}
          onClick={() => {
            setTab("friends");
            void refreshFriends();
            onNotificationsChanged?.();
          }}
        >
          <Users size={15} />
          Friends ({friendsState.friends.length})
          {(friendsState.requests.length + (notifications?.unread_messages ?? 0)) > 0 && (
            <span className="notif-count">
              <span className="nav-reminder-dot" />
              {friendsState.requests.length + (notifications?.unread_messages ?? 0)}
            </span>
          )}
        </button>
        <button
          type="button"
          className={`nav-pill ${tab === "add-friends" ? "active" : ""}`}
          onClick={() => setTab("add-friends")}
        >
          <UserPlus size={15} />
          Add Friends
        </button>
      </div>

      {banner && <div className="lib-status-ok" style={{ marginBottom: 16 }}>{banner}</div>}

      {tab === "projects" && (
        <>
          {projects.length === 0 ? (
            <div className="empty-state">
              <Code2 size={36} color="var(--accent-cyan)" style={{ marginBottom: 12 }} />
              <h2 style={{ margin: "0 0 8px" }}>No saved projects yet</h2>
              <p style={{ margin: "0 0 20px", color: "var(--text-secondary)" }}>
                Create a project in Let&apos;s Code and save it here to manage visibility
                (Private or Public Only View / View &amp; Edit).
              </p>
              <button type="button" className="btn btn-primary" onClick={onCreateNew}>
                <Plus size={16} />
                Start Coding
              </button>
            </div>
          ) : (
            <div className="projects-grid">
              {projects.map((project) => (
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
        </>
      )}

      {tab === "friends" && (
        <div className="friends-panel">
          <div className="filter-pills" style={{ marginBottom: 20 }}>
            <button
              type="button"
              className={`nav-pill ${friendSubTab === "friends" ? "active" : ""}`}
              onClick={() => setFriendSubTab("friends")}
            >
              <UserCheck size={14} />
              Friends ({friendsState.friends.length})
            </button>
            <button
              type="button"
              className={`nav-pill ${friendSubTab === "chat" ? "active" : ""}`}
              onClick={() => setFriendSubTab("chat")}
            >
              <MessageSquare size={14} />
              Chat
              {(notifications?.unread_messages ?? 0) > 0 && (
                <span className="notif-count">
                  <span className="nav-reminder-dot" />
                  {notifications?.unread_messages}
                </span>
              )}
            </button>
            <button
              type="button"
              className={`nav-pill ${friendSubTab === "requests" ? "active" : ""}`}
              onClick={() => setFriendSubTab("requests")}
            >
              Requests ({friendsState.requests.length})
              {friendsState.requests.length > 0 && (
                <span className="nav-reminder-dot" />
              )}
            </button>
            <button
              type="button"
              className={`nav-pill ${friendSubTab === "requested" ? "active" : ""}`}
              onClick={() => setFriendSubTab("requested")}
            >
              Requested ({friendsState.requested.length})
            </button>
          </div>

          {friendSubTab === "chat" && (
            <FriendsChatPanel
              activeProfile={activeProfile}
              friends={friendsState.friends}
              initialRoomId={activeChatRoomId}
              onNotificationsChanged={onNotificationsChanged}
            />
          )}

          {friendSubTab === "friends" && (
            friendsState.friends.length === 0 ? (
              <div className="empty-state">
                <Users size={34} color="var(--accent-cyan)" style={{ marginBottom: 10 }} />
                <h3 style={{ margin: "0 0 8px" }}>No friends yet</h3>
                <p style={{ margin: "0 0 18px", color: "var(--text-secondary)" }}>
                  Go to Add Friends and search by username to connect with other coders.
                </p>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => setTab("add-friends")}
                >
                  <UserPlus size={15} />
                  Add Friends
                </button>
              </div>
            ) : (
              <div className="friends-grid">
                {friendsState.friends.map((friend) => (
                  <div key={friend.id} className="friend-card">
                    <button
                      type="button"
                      className="friend-card-main"
                      onClick={() => onOpenFriendDetail(friend.id)}
                      title={`View ${friend.name}'s profile and public projects`}
                    >
                      <AvatarBadge
                        name={friend.name}
                        avatarColor={friend.avatar_color}
                        avatarImage={friend.avatar_image}
                        className="profile-avatar-lg"
                        style={{ width: 46, height: 46, fontSize: "0.95rem" }}
                      />
                      <div style={{ textAlign: "left", minWidth: 0, flex: 1 }}>
                        <div style={{ fontWeight: 700, fontSize: "1rem" }}>{friend.name}</div>
                        <div
                          style={{
                            color: "var(--accent-cyan)",
                            fontFamily: "var(--font-mono)",
                            fontSize: "0.8rem",
                          }}
                        >
                          @{friend.username}
                        </div>
                        {friend.bio && (
                          <div style={{ color: "var(--text-secondary)", fontSize: "0.8rem", marginTop: 4 }}>
                            {friend.bio}
                          </div>
                        )}
                      </div>
                    </button>

                    <div className="friend-card-actions">
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => onOpenFriendDetail(friend.id)}
                      >
                        View Profile &amp; Projects
                      </button>
                      <button
                        type="button"
                        className="btn btn-save"
                        disabled={busyId === friend.id}
                        onClick={() => void handleOpenFriendChat(friend.id)}
                      >
                        <MessageSquare size={14} />
                        Chat
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        disabled={busyId === friend.id}
                        onClick={() => void handleUnfriend(friend.id)}
                      >
                        <UserMinus size={14} />
                        Unfriend
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )
          )}

          {friendSubTab === "requests" && (
            friendsState.requests.length === 0 ? (
              <div className="empty-state">No incoming friend requests right now.</div>
            ) : (
              <div className="friends-grid">
                {friendsState.requests.map((req) => (
                  <div key={req.request_id} className="friend-card">
                    <div className="friend-card-main" style={{ cursor: "default" }}>
                      <AvatarBadge
                        name={req.user.name}
                        avatarColor={req.user.avatar_color}
                        avatarImage={req.user.avatar_image}
                        className="profile-avatar-lg"
                        style={{ width: 44, height: 44, fontSize: "0.9rem" }}
                      />
                      <div>
                        <div style={{ fontWeight: 700 }}>{req.user.name}</div>
                        <div style={{ color: "var(--accent-cyan)", fontFamily: "var(--font-mono)", fontSize: "0.8rem" }}>
                          @{req.user.username}
                        </div>
                      </div>
                    </div>
                    <div className="friend-card-actions">
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={busyId === req.request_id}
                        onClick={() => void handleAccept(req.request_id)}
                      >
                        <Check size={14} />
                        Accept
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        disabled={busyId === req.request_id}
                        onClick={() => void handleDecline(req.request_id)}
                      >
                        <X size={14} />
                        Decline
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )
          )}

          {friendSubTab === "requested" && (
            friendsState.requested.length === 0 ? (
              <div className="empty-state">You have no pending outgoing friend requests.</div>
            ) : (
              <div className="friends-grid">
                {friendsState.requested.map((req) => (
                  <div key={req.request_id} className="friend-card">
                    <div className="friend-card-main" style={{ cursor: "default" }}>
                      <AvatarBadge
                        name={req.user.name}
                        avatarColor={req.user.avatar_color}
                        avatarImage={req.user.avatar_image}
                        className="profile-avatar-lg"
                        style={{ width: 44, height: 44, fontSize: "0.9rem" }}
                      />
                      <div>
                        <div style={{ fontWeight: 700 }}>{req.user.name}</div>
                        <div style={{ color: "var(--accent-cyan)", fontFamily: "var(--font-mono)", fontSize: "0.8rem" }}>
                          @{req.user.username}
                        </div>
                      </div>
                    </div>
                    <div className="friend-card-actions">
                      <span className="tech-tag tech-tag-violet">Request Sent</span>
                      <button
                        type="button"
                        className="btn btn-danger"
                        disabled={busyId === req.request_id}
                        onClick={() => void handleCancelOutgoing(req.request_id)}
                      >
                        <X size={14} />
                        Remove Request
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )
          )}
        </div>
      )}

      {tab === "add-friends" && (
        <div className="friends-panel">
          <form className="add-friend-search-form" onSubmit={(e) => void handleSearchUsers(e)}>
            <div className="search-box" style={{ maxWidth: 460 }}>
              <Search size={16} color="var(--text-muted)" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search users by unique username..."
                aria-label="Search users by username"
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={searching}>
              <Search size={15} />
              {searching ? "Searching..." : "Search"}
            </button>
          </form>

          {searchResults.length === 0 ? (
            <div className="empty-state">
              Enter a username above to find coders and send a friend request.
            </div>
          ) : (
            <div className="friends-grid">
              {searchResults.map((user) => (
                <div key={user.id} className="friend-card">
                  <div className="friend-card-main" style={{ cursor: "default" }}>
                    <AvatarBadge
                      name={user.name}
                      avatarColor={user.avatar_color}
                      avatarImage={user.avatar_image}
                      className="profile-avatar-lg"
                      style={{ width: 44, height: 44, fontSize: "0.9rem" }}
                    />
                    <div>
                      <div style={{ fontWeight: 700 }}>{user.name}</div>
                      <div style={{ color: "var(--accent-cyan)", fontFamily: "var(--font-mono)", fontSize: "0.8rem" }}>
                        @{user.username}
                      </div>
                      {user.bio && (
                        <div style={{ color: "var(--text-secondary)", fontSize: "0.8rem", marginTop: 4 }}>
                          {user.bio}
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="friend-card-actions">
                    {user.relationship === "friends" ? (
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => onOpenFriendDetail(user.id)}
                      >
                        <UserCheck size={14} />
                        Friends • View Profile
                      </button>
                    ) : user.relationship === "requested" && user.request_id ? (
                      <button
                        type="button"
                        className="btn btn-danger"
                        disabled={busyId === user.request_id}
                        onClick={() => void handleCancelOutgoing(user.request_id!)}
                      >
                        Remove Request
                      </button>
                    ) : user.relationship === "incoming" && user.request_id ? (
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={busyId === user.request_id}
                        onClick={() => void handleAccept(user.request_id!)}
                      >
                        Accept Incoming Request
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={busyId === user.id}
                        onClick={() => void handleSendAddFriend(user.username, user.id)}
                      >
                        <UserPlus size={14} />
                        Add Friend
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </main>
  );
}

interface FriendDetailViewProps {
  friendId: string;
  languages: LanguageSpec[];
  onBack: () => void;
  onOpenProject: (project: Project) => void;
}

export function FriendDetailView({
  friendId,
  languages,
  onBack,
  onOpenProject,
}: FriendDetailViewProps) {
  const [data, setData] = useState<FriendDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const langMap = useMemo(
    () => Object.fromEntries(languages.map((l) => [l.id, l])),
    [languages]
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    void fetchFriendDetail(friendId)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not load friend profile.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [friendId]);

  if (loading) {
    return (
      <main className="projects-container">
        <div className="empty-state">Loading friend profile...</div>
      </main>
    );
  }

  if (error || !data) {
    return (
      <main className="projects-container">
        <div className="empty-state">
          <p style={{ color: "var(--accent-rose)", marginBottom: 16 }}>{error ?? "Friend not found."}</p>
          <button type="button" className="btn" onClick={onBack}>
            <ArrowLeft size={15} />
            Back to Dashboard
          </button>
        </div>
      </main>
    );
  }

  const { friend, projects } = data;
  const favStyle = getTechStyle(friend.preferred_language);

  return (
    <main className="projects-container">
      <div style={{ marginBottom: 20 }}>
        <button type="button" className="btn" onClick={onBack}>
          <ArrowLeft size={15} />
          Back to Friends
        </button>
      </div>

      <section className="friend-profile-banner">
        <AvatarBadge
          name={friend.name}
          avatarColor={friend.avatar_color}
          avatarImage={friend.avatar_image}
          className="profile-avatar-lg"
          style={{ width: 66, height: 66, fontSize: "1.35rem" }}
        />
        <div style={{ flex: 1, minWidth: 0 }}>
          <h1 style={{ margin: "0 0 4px", fontSize: "1.55rem" }}>{friend.name}</h1>
          <div style={{ color: "var(--accent-cyan)", fontFamily: "var(--font-mono)", fontSize: "0.9rem" }}>
            @{friend.username}
          </div>
          {friend.bio && (
            <p style={{ margin: "8px 0 0", color: "var(--text-secondary)", fontSize: "0.92rem" }}>
              {friend.bio}
            </p>
          )}
        </div>
        <span
          className="mini-tag"
          style={{ color: favStyle.accent, borderColor: favStyle.border, background: favStyle.bg }}
        >
          Loves {langMap[friend.preferred_language]?.name ?? friend.preferred_language}
        </span>
      </section>

      <h2 style={{ margin: "28px 0 16px", fontSize: "1.25rem" }}>
        Public Projects ({projects.length})
      </h2>

      {projects.length === 0 ? (
        <div className="empty-state">
          @{friend.username} hasn&apos;t shared any public projects yet.
        </div>
      ) : (
        <div className="projects-grid">
          {projects.map((project) => (
            <ProjectCard
              key={project.id}
              project={project}
              language={langMap[project.language]}
              onOpenProject={onOpenProject}
            />
          ))}
        </div>
      )}
    </main>
  );
}
