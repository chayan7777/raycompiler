import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowLeftRight,
  Check,
  Copy,
  Edit3,
  ImagePlus,
  KeyRound,
  LogIn,
  LogOut,
  ShieldAlert,
  Trash2,
  User,
  UserPlus,
  X,
} from "lucide-react";
import {
  changeProfilePassword,
  createProfile,
  deleteProfile,
  loginProfile,
  logoutProfile,
  recoverProfilePasskey,
  updateProfile,
  verifyProfilePassword,
} from "../api";
import { getTechStyle } from "../techColors";
import type {
  LanguageSpec,
  ProfileState,
  SavedAccountEntry,
  UserProfile,
} from "../types";
import { readDeviceImageAsDataUrl } from "../utils/imageUpload";
import { AvatarBadge } from "./AvatarBadge";

const AVATAR_COLORS = [
  "#22d3ee",
  "#3b82f6",
  "#a855f7",
  "#10b981",
  "#f59e0b",
  "#f472b6",
];

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

interface ProfileModalProps {
  isOpen: boolean;
  initialAuthMode?: "choose" | "create" | "login" | "switch";
  languages: LanguageSpec[];
  activeProfile: UserProfile | null;
  savedAccounts?: SavedAccountEntry[];
  onClose: () => void;
  onProfileStateChange: (
    state: ProfileState,
    reason?: "signout" | "delete" | "switch"
  ) => void;
  onSwitchAccount?: (account: SavedAccountEntry) => Promise<void>;
  onRemoveSavedAccount?: (profileId: string) => void;
  onOpenForgotPassword?: () => void;
}

export function ProfileModal({
  isOpen,
  initialAuthMode = "choose",
  languages,
  activeProfile,
  savedAccounts = [],
  onClose,
  onProfileStateChange,
  onSwitchAccount,
  onRemoveSavedAccount,
  onOpenForgotPassword,
}: ProfileModalProps) {
  const [mode, setMode] = useState<
    "view" | "choose" | "create" | "login" | "recover" | "edit" | "password" | "switch"
  >(
    initialAuthMode === "switch"
      ? "switch"
      : activeProfile
      ? "view"
      : initialAuthMode
  );
  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [passkey, setPasskey] = useState("");
  const [oldPassword, setOldPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [passwordStep, setPasswordStep] = useState<"old" | "new" | "done">("old");
  const [passwordSuccess, setPasswordSuccess] = useState<string | null>(null);
  const [recoveryCodeInput, setRecoveryCodeInput] = useState("");
  const [email, setEmail] = useState("");
  const [bio, setBio] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState("python");
  const [avatarColor, setAvatarColor] = useState(AVATAR_COLORS[0]);
  const [avatarImage, setAvatarImage] = useState("");
  const [processingImage, setProcessingImage] = useState(false);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const [issuedRecoveryCode, setIssuedRecoveryCode] = useState<string | null>(null);
  const [copiedRecovery, setCopiedRecovery] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wasOpenRef = useRef(false);

  useEffect(() => {
    if (!isOpen) {
      wasOpenRef.current = false;
      return;
    }
    const justOpened = !wasOpenRef.current;
    wasOpenRef.current = true;
    if (!justOpened) return;

    setError(null);
    setPasswordSuccess(null);
    setConfirmDelete(false);
    setIssuedRecoveryCode(null);
    if (initialAuthMode === "switch") {
      setMode("switch");
    } else if (activeProfile) {
      setMode("view");
    } else {
      setMode(initialAuthMode);
      setName("");
      setUsername("");
      setPasskey("");
      setRecoveryCodeInput("");
      setEmail("");
      setBio("");
      setPreferredLanguage("python");
      setAvatarColor(AVATAR_COLORS[0]);
      setAvatarImage("");
    }
  }, [isOpen, activeProfile, initialAuthMode]);

  if (!isOpen) return null;

  const startEdit = () => {
    if (!activeProfile) return;
    setName(activeProfile.name);
    setUsername(activeProfile.username);
    setPasskey("");
    setEmail(activeProfile.email);
    setBio(activeProfile.bio);
    setPreferredLanguage(activeProfile.preferred_language);
    setAvatarColor(activeProfile.avatar_color || AVATAR_COLORS[0]);
    setAvatarImage(activeProfile.avatar_image || "");
    setError(null);
    setPasswordSuccess(null);
    setMode("edit");
  };

  const startChangePassword = () => {
    if (!activeProfile) return;
    setOldPassword("");
    setNewPassword("");
    setConfirmNewPassword("");
    setPasswordStep("old");
    setError(null);
    setPasswordSuccess(null);
    setMode("password");
  };

  const handleVerifyOldPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!oldPassword) {
      setError("Please enter your old password first.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await verifyProfilePassword(oldPassword);
      setNewPassword("");
      setConfirmNewPassword("");
      setPasswordStep("new");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Old password is incorrect.");
    } finally {
      setSaving(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!oldPassword) {
      setError("Please verify your old password first.");
      setPasswordStep("old");
      return;
    }
    if (newPassword.length < 4) {
      setError("New password must be at least 4 characters.");
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setError("New passwords do not match.");
      return;
    }
    setSaving(true);
    setError(null);
    setPasswordSuccess(null);
    try {
      const nextState = await changeProfilePassword({
        old_password: oldPassword,
        new_password: newPassword,
      });
      onProfileStateChange(nextState);
      setOldPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      setPasswordSuccess("Password updated successfully.");
      setPasswordStep("done");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change password.");
    } finally {
      setSaving(false);
    }
  };

  const handleImageFileSelected = async (file?: File | null) => {
    if (!file) return;
    setProcessingImage(true);
    setError(null);
    try {
      const dataUrl = await readDeviceImageAsDataUrl(file);
      setAvatarImage(dataUrl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load selected image.");
    } finally {
      setProcessingImage(false);
      if (imageInputRef.current) {
        imageInputRef.current.value = "";
      }
    }
  };

  const handleCopyRecovery = async () => {
    if (!issuedRecoveryCode) return;
    try {
      await navigator.clipboard.writeText(issuedRecoveryCode);
      setCopiedRecovery(true);
      setTimeout(() => setCopiedRecovery(false), 1800);
    } catch {
      // Clipboard unavailable.
    }
  };

  const handleCreateOrEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Please enter your name.");
      return;
    }
    const cleanHandle = username.trim().replace(/^@+/, "");
    if (!cleanHandle || /\s/.test(cleanHandle)) {
      setError("Username must be a unique handle with no spaces.");
      return;
    }
    if (mode === "create" && passkey.length < 4) {
      setError("Passkey must be at least 4 characters.");
      return;
    }
    if (mode === "edit" && passkey && passkey.length < 4) {
      setError("New passkey must be at least 4 characters.");
      return;
    }

    setSaving(true);
    setError(null);
    try {
      if (mode === "edit" && activeProfile) {
        const nextState = await updateProfile(activeProfile.id, {
          name: name.trim(),
          username: cleanHandle,
          email: email.trim(),
          bio: bio.trim(),
          preferred_language: preferredLanguage,
          avatar_color: avatarColor,
          avatar_image: avatarImage,
          ...(passkey ? { new_passkey: passkey } : {}),
        });
        onProfileStateChange(nextState);
        setMode("view");
      } else {
        const nextState = await createProfile({
          name: name.trim(),
          username: cleanHandle,
          passkey,
          email: email.trim(),
          bio: bio.trim(),
          preferred_language: preferredLanguage,
          avatar_color: avatarColor,
          avatar_image: avatarImage,
        });
        onProfileStateChange(nextState);
        setIssuedRecoveryCode(nextState.recovery_code ?? null);
        setMode("view");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const nextState = await loginProfile({
        username: username.trim().replace(/^@+/, ""),
        passkey,
      });
      onProfileStateChange(nextState);
      setPasskey("");
      setMode("view");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid username or passkey.");
    } finally {
      setSaving(false);
    }
  };

  const handleRecover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (passkey.length < 4) {
      setError("New passkey must be at least 4 characters.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const nextState = await recoverProfilePasskey({
        username: username.trim().replace(/^@+/, ""),
        recovery_code: recoveryCodeInput.trim(),
        new_passkey: passkey,
      });
      onProfileStateChange(nextState);
      setIssuedRecoveryCode(nextState.recovery_code ?? null);
      setPasskey("");
      setRecoveryCodeInput("");
      setMode("view");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid username or recovery code.");
    } finally {
      setSaving(false);
    }
  };

  const handleSignOut = async () => {
    setSaving(true);
    try {
      const nextState = await logoutProfile();
      onProfileStateChange(nextState, "signout");
      setIssuedRecoveryCode(null);
      setUsername("");
      setPasskey("");
      setMode("login");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteAccount = async () => {
    if (!activeProfile) return;
    setSaving(true);
    try {
      const nextState = await deleteProfile(activeProfile.id);
      onProfileStateChange(nextState, "delete");
      setIssuedRecoveryCode(null);
      setConfirmDelete(false);
      setMode("create");
    } finally {
      setSaving(false);
    }
  };

  const handleSwitchSaved = async (account: SavedAccountEntry) => {
    if (!onSwitchAccount) return;
    if (activeProfile && account.id === activeProfile.id) {
      setMode("view");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await onSwitchAccount(account);
      setMode("view");
      onClose();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Saved session expired. Please log in again."
      );
      setUsername(account.username);
      setPasskey("");
      setMode("login");
    } finally {
      setSaving(false);
    }
  };

  const openLoginForm = () => {
    setError(null);
    setUsername("");
    setPasskey("");
    setMode("login");
  };

  const openCreateForm = () => {
    setError(null);
    setName("");
    setUsername("");
    setPasskey("");
    setEmail("");
    setBio("");
    setPreferredLanguage("python");
    setAvatarColor(AVATAR_COLORS[0]);
    setAvatarImage("");
    setMode("create");
  };

  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="User profile"
      onClick={onClose}
    >
      <div className="profile-modal" onClick={(e) => e.stopPropagation()}>
        <div className="profile-modal-header">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <User size={18} color="var(--accent-cyan)" />
            <h2 style={{ margin: 0, fontSize: "1.1rem", fontWeight: 700 }}>
              {mode === "choose"
                ? "Profile"
                : mode === "switch"
                ? "Switch Account"
                : mode === "create"
                ? "Create Account"
                : mode === "login"
                ? "Log In"
                : mode === "recover"
                ? "Reset Forgotten Passkey"
                : mode === "password"
                ? "Change Password"
                : mode === "edit"
                ? "Edit Profile"
                : "User Profile"}
            </h2>
          </div>
          <button
            type="button"
            className="arrow-nav-btn"
            onClick={onClose}
            aria-label="Close profile dialog"
          >
            <X size={16} />
          </button>
        </div>

        {!activeProfile && mode !== "choose" && mode !== "switch" && (
          <div className="auth-mode-tabs">
            <button
              type="button"
              className={`nav-pill ${mode === "create" ? "active" : ""}`}
              onClick={openCreateForm}
            >
              <UserPlus size={14} />
              Create Account
            </button>
            <button
              type="button"
              className={`nav-pill ${mode === "login" ? "active" : ""}`}
              onClick={openLoginForm}
            >
              <LogIn size={14} />
              Log In
            </button>
            {savedAccounts.length > 0 && (
              <button
                type="button"
                className="nav-pill"
                onClick={() => {
                  setError(null);
                  setMode("switch");
                }}
              >
                <ArrowLeftRight size={14} />
                Saved ({savedAccounts.length})
              </button>
            )}
          </div>
        )}

        {activeProfile && (mode === "login" || mode === "create") && (
          <div className="auth-mode-tabs" style={{ justifyContent: "space-between", alignItems: "center" }}>
            <div style={{ display: "flex", gap: 6 }}>
              <button
                type="button"
                className={`nav-pill ${mode === "login" ? "active" : ""}`}
                onClick={openLoginForm}
              >
                <LogIn size={14} />
                Log In
              </button>
              <button
                type="button"
                className={`nav-pill ${mode === "create" ? "active" : ""}`}
                onClick={openCreateForm}
              >
                <UserPlus size={14} />
                Create Account
              </button>
            </div>
            <button
              type="button"
              className="btn"
              onClick={() => {
                setError(null);
                setMode("switch");
              }}
            >
              <ArrowLeft size={14} />
              Back
            </button>
          </div>
        )}

        {error && <div className="profile-error">{error}</div>}

        {mode === "switch" ? (
          <div className="switch-accounts-panel">
            <p className="switch-accounts-hint">
              Pick a remembered account on this device to switch immediately, or sign into another account.
            </p>
            {savedAccounts.length > 0 ? (
              <div className="switch-account-list">
                {savedAccounts.map((acc) => {
                  const isCurrent = activeProfile?.id === acc.id;
                  return (
                    <div
                      key={acc.id}
                      className={`switch-account-row ${isCurrent ? "current" : ""}`}
                    >
                      <button
                        type="button"
                        className="switch-account-select-btn"
                        disabled={saving}
                        onClick={() => void handleSwitchSaved(acc)}
                      >
                        <AvatarBadge
                          name={acc.name}
                          avatarColor={acc.avatar_color}
                          avatarImage={acc.avatar_image}
                          className="switch-account-avatar"
                        />
                        <span className="switch-account-meta">
                          <strong>{acc.name}</strong>
                          <small>@{acc.username}</small>
                        </span>
                        {isCurrent ? (
                          <span className="switch-active-pill">
                            <Check size={12} /> Active
                          </span>
                        ) : (
                          <span className="switch-go-pill">Switch</span>
                        )}
                      </button>
                      {onRemoveSavedAccount && !isCurrent && (
                        <button
                          type="button"
                          className="switch-forget-btn"
                          title={`Forget @${acc.username} from this device`}
                          aria-label={`Forget @${acc.username}`}
                          disabled={saving}
                          onClick={() => onRemoveSavedAccount(acc.id)}
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="switch-empty-note">
                No other accounts saved on this device yet. Add an account below to switch between accounts anytime.
              </div>
            )}

            <div className="switch-add-actions">
              <button
                type="button"
                className="btn btn-primary"
                onClick={openLoginForm}
                disabled={saving}
              >
                <LogIn size={15} />
                Log In to Another Account
              </button>
              <button
                type="button"
                className="btn"
                onClick={openCreateForm}
                disabled={saving}
              >
                <UserPlus size={15} />
                Create New Account
              </button>
              {activeProfile && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setError(null);
                    setMode("view");
                  }}
                  disabled={saving}
                >
                  <ArrowLeft size={15} />
                  Back to Profile
                </button>
              )}
            </div>
          </div>
        ) : !activeProfile && mode === "choose" ? (
          <div className="profile-auth-chooser">
            <button
              type="button"
              className="profile-auth-option-card"
              onClick={openCreateForm}
            >
              <span className="profile-auth-option-icon create">
                <UserPlus size={20} />
              </span>
              <span className="profile-auth-option-text">
                <strong>Create Account</strong>
                <small>Set up a new Ray Compiler developer profile</small>
              </span>
            </button>
            <button
              type="button"
              className="profile-auth-option-card"
              onClick={openLoginForm}
            >
              <span className="profile-auth-option-icon login">
                <LogIn size={20} />
              </span>
              <span className="profile-auth-option-text">
                <strong>Log In</strong>
                <small>Sign in to your existing account with passkey</small>
              </span>
            </button>
            {savedAccounts.length > 0 && (
              <button
                type="button"
                className="profile-auth-option-card"
                onClick={() => {
                  setError(null);
                  setMode("switch");
                }}
              >
                <span className="profile-auth-option-icon switch">
                  <ArrowLeftRight size={20} />
                </span>
                <span className="profile-auth-option-text">
                  <strong>Switch Saved Account</strong>
                  <small>{savedAccounts.length} remembered account{savedAccounts.length === 1 ? "" : "s"} on this device</small>
                </span>
              </button>
            )}
          </div>
        ) : (
          <>

        {issuedRecoveryCode && (
          <div className="recovery-banner">
            <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700 }}>
              <ShieldAlert size={16} color="#fbbf24" />
              Save Your Passkey Recovery Code
            </div>
            <div style={{ fontSize: "0.82rem", color: "var(--text-primary)" }}>
              If you ever forget your passkey, use this one-time code with your username to reset it:
            </div>
            <div className="recovery-code-row">
              <code>{issuedRecoveryCode}</code>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn" onClick={() => void handleCopyRecovery()}>
                  {copiedRecovery ? <Check size={14} /> : <Copy size={14} />}
                  {copiedRecovery ? "Copied" : "Copy"}
                </button>
                <button type="button" className="btn btn-primary" onClick={onClose}>
                  Continue
                </button>
              </div>
            </div>
          </div>
        )}

        {mode === "view" && activeProfile ? (
          <div className="profile-view-body">
            {passwordSuccess && (
              <div className="lib-status-ok">{passwordSuccess}</div>
            )}
            <div className="profile-hero-card">
              <AvatarBadge
                name={activeProfile.name}
                avatarColor={activeProfile.avatar_color}
                avatarImage={activeProfile.avatar_image}
                className="profile-avatar-lg"
              />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: "1.18rem", fontWeight: 700 }}>
                  {activeProfile.name}
                </div>
                <div
                  style={{
                    color: "var(--accent-cyan)",
                    fontFamily: "var(--font-mono)",
                    fontSize: "0.84rem",
                    marginBottom: 6,
                  }}
                >
                  @{activeProfile.username}
                </div>
                {activeProfile.email && (
                  <div style={{ color: "var(--text-secondary)", fontSize: "0.84rem" }}>
                    {activeProfile.email}
                  </div>
                )}
              </div>
              <span
                className="mini-tag"
                style={{
                  color: getTechStyle(activeProfile.preferred_language).accent,
                  borderColor: getTechStyle(activeProfile.preferred_language).border,
                  background: getTechStyle(activeProfile.preferred_language).bg,
                }}
              >
                {languages.find((l) => l.id === activeProfile.preferred_language)?.name ??
                  activeProfile.preferred_language}
              </span>
            </div>

            {activeProfile.bio && <p className="profile-bio-box">{activeProfile.bio}</p>}

            <div className="profile-actions-row">
              <button type="button" className="btn btn-primary" onClick={startEdit}>
                <Edit3 size={15} />
                Edit Profile
              </button>
              <button type="button" className="btn" onClick={startChangePassword}>
                <KeyRound size={15} />
                Change Password
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setError(null);
                  setMode("switch");
                }}
                disabled={saving}
              >
                <ArrowLeftRight size={15} />
                Switch Account
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => void handleSignOut()}
                disabled={saving}
              >
                <LogOut size={15} />
                Sign Out
              </button>
              {confirmDelete ? (
                <>
                  <button
                    type="button"
                    className="btn btn-danger"
                    onClick={() => void handleDeleteAccount()}
                    disabled={saving}
                  >
                    Confirm Delete
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => setConfirmDelete(false)}
                  >
                    Cancel
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  className="btn btn-danger"
                  onClick={() => setConfirmDelete(true)}
                >
                  <Trash2 size={14} />
                  Delete
                </button>
              )}
            </div>
          </div>
        ) : mode === "login" ? (
          <form className="profile-form" onSubmit={(e) => void handleLogin(e)}>
            <label className="form-field">
              <span>Unique Username *</span>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Enter your username"
                required
              />
            </label>
            <label className="form-field">
              <span>Passkey *</span>
              <input
                type="password"
                value={passkey}
                onChange={(e) => setPasskey(e.target.value)}
                placeholder="Enter your passkey"
                required
              />
            </label>
            <div className="profile-actions-row">
              <button type="submit" className="btn btn-primary" disabled={saving}>
                <LogIn size={15} />
                {saving ? "Signing in..." : "Sign In"}
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setError(null);
                  if (onOpenForgotPassword) {
                    onOpenForgotPassword();
                  } else {
                    setMode("recover");
                  }
                }}
              >
                <KeyRound size={15} />
                Forgot Password?
              </button>
            </div>
          </form>
        ) : mode === "password" && activeProfile ? (
          passwordStep === "old" ? (
            <form className="profile-form" onSubmit={(e) => void handleVerifyOldPassword(e)}>
              <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                Step 1 of 2 — Enter your current password to continue.
              </div>
              <label className="form-field">
                <span>Old Password *</span>
                <input
                  type="password"
                  value={oldPassword}
                  onChange={(e) => setOldPassword(e.target.value)}
                  placeholder="Enter your old password"
                  required
                  autoFocus
                />
              </label>

              <div className="profile-actions-row">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={saving || !oldPassword}
                >
                  <KeyRound size={15} />
                  {saving ? "Checking..." : "Next"}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setError(null);
                    setMode("view");
                  }}
                  disabled={saving}
                >
                  <ArrowLeft size={15} />
                  Back
                </button>
              </div>
            </form>
          ) : passwordStep === "new" ? (
            <form className="profile-form" onSubmit={(e) => void handleChangePassword(e)}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 6,
                  fontSize: "0.8rem",
                  color: "#34d399",
                  fontWeight: 600,
                }}
              >
                <Check size={14} />
                Step 2 of 2 — Old password verified. Enter your new password.
              </div>

              <label className="form-field">
                <span>New Password (min 4 chars) *</span>
                <input
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Enter your new password"
                  required
                  autoFocus
                />
              </label>

              <label className="form-field">
                <span>Confirm New Password *</span>
                <input
                  type="password"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  placeholder="Re-enter your new password"
                  required
                />
              </label>

              {!(newPassword.length >= 4 && confirmNewPassword === newPassword) && (
                <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                  {newPassword.length < 4
                    ? "Enter a new password (at least 4 characters) and confirm it to show Change Password."
                    : "Re-enter the matching new password above to show Change Password."}
                </div>
              )}

              <div className="profile-actions-row">
                {newPassword.length >= 4 && confirmNewPassword === newPassword && (
                  <button type="submit" className="btn btn-primary" disabled={saving}>
                    <KeyRound size={15} />
                    {saving ? "Changing..." : "Change Password"}
                  </button>
                )}
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setError(null);
                    setNewPassword("");
                    setConfirmNewPassword("");
                    setPasswordStep("old");
                  }}
                  disabled={saving}
                >
                  <ArrowLeft size={15} />
                  Back
                </button>
              </div>
            </form>
          ) : (
            <div className="profile-form">
              <div className="recovery-banner" style={{ borderColor: "rgba(16, 185, 129, 0.4)" }}>
                <div className="recovery-header" style={{ color: "#34d399" }}>
                  <Check size={16} />
                  Password changed successfully
                </div>
                <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
                  Your account now uses your new password.
                </div>
              </div>
              <div className="profile-actions-row">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => {
                    setError(null);
                    setMode("view");
                  }}
                >
                  Back to Profile
                </button>
              </div>
            </div>
          )
        ) : mode === "recover" ? (
          <form className="profile-form" onSubmit={(e) => void handleRecover(e)}>
            <label className="form-field">
              <span>Unique Username *</span>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Enter your username"
                required
              />
            </label>
            <label className="form-field">
              <span>Recovery Code *</span>
              <input
                type="text"
                value={recoveryCodeInput}
                onChange={(e) => setRecoveryCodeInput(e.target.value)}
                placeholder="e.g. RAY-A1B2-C3D4"
                required
              />
            </label>
            <label className="form-field">
              <span>New Passkey (min 4 chars) *</span>
              <input
                type="password"
                value={passkey}
                onChange={(e) => setPasskey(e.target.value)}
                placeholder="Choose a new passkey"
                required
              />
            </label>
            <div className="profile-actions-row">
              <button type="submit" className="btn btn-primary" disabled={saving}>
                <KeyRound size={15} />
                {saving ? "Resetting..." : "Reset Passkey & Sign In"}
              </button>
            </div>
          </form>
        ) : (
          <form className="profile-form" onSubmit={(e) => void handleCreateOrEdit(e)}>
            <div
              className="profile-preview-row"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                void handleImageFileSelected(e.dataTransfer.files?.[0]);
              }}
            >
              {avatarImage ? (
                <AvatarBadge
                  name={name || "User"}
                  avatarColor={avatarColor}
                  avatarImage={avatarImage}
                  className="profile-avatar-lg"
                />
              ) : (
                <div
                  className="profile-avatar-lg"
                  style={{
                    background: `${avatarColor}22`,
                    borderColor: avatarColor,
                    color: avatarColor,
                  }}
                >
                  {name.trim() ? getInitials(name) : <User size={24} />}
                </div>
              )}
              <div style={{ flex: 1 }}>
                <div className="avatar-upload-controls">
                  <input
                    ref={imageInputRef}
                    type="file"
                    accept="image/*"
                    className="sr-only-file-input"
                    onChange={(e) => void handleImageFileSelected(e.target.files?.[0])}
                    aria-label="Upload user profile image from device"
                  />
                  <button
                    type="button"
                    className="btn"
                    onClick={() => imageInputRef.current?.click()}
                    disabled={processingImage}
                  >
                    <ImagePlus size={15} />
                    {processingImage
                      ? "Loading Image..."
                      : avatarImage
                      ? "Change Image"
                      : "Upload Image"}
                  </button>
                  {avatarImage && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setAvatarImage("")}
                      disabled={processingImage}
                    >
                      Remove Photo
                    </button>
                  )}
                </div>
                <div style={{ fontSize: "0.75rem", color: "var(--text-muted)", margin: "6px 0 8px" }}>
                  Choose or drop any image from your device (PNG, JPG, WebP, GIF, SVG, BMP, HEIC...)
                </div>
                <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)", marginBottom: 6 }}>
                  Accent Color
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {AVATAR_COLORS.map((color) => (
                    <button
                      key={color}
                      type="button"
                      className={`color-swatch ${avatarColor === color ? "selected" : ""}`}
                      style={{ background: color }}
                      onClick={() => setAvatarColor(color)}
                      aria-label={`Select color ${color}`}
                    >
                      {avatarColor === color && <Check size={13} color="#060911" />}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="form-grid">
              <label className="form-field">
                <span>Full Name *</span>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Enter your full name"
                  required
                />
              </label>

              <label className="form-field">
                <span>Unique Username *</span>
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Choose a unique username"
                  required
                />
              </label>

              {mode === "create" && (
                <label className="form-field">
                  <span>Passkey (min 4 chars) *</span>
                  <input
                    type="password"
                    value={passkey}
                    onChange={(e) => setPasskey(e.target.value)}
                    placeholder="Create a passkey"
                    required
                  />
                </label>
              )}

              <label className="form-field">
                <span>Favorite Language</span>
                <select
                  value={preferredLanguage}
                  onChange={(e) => setPreferredLanguage(e.target.value)}
                >
                  {languages.map((lang) => (
                    <option key={lang.id} value={lang.id}>
                      {lang.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            <label className="form-field">
              <span>{mode === "create" ? "Registered Email *" : "Registered Email"}</span>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required={mode === "create"}
              />
            </label>

            <label className="form-field">
              <span>Bio / Role (optional)</span>
              <textarea
                rows={2}
                value={bio}
                onChange={(e) => setBio(e.target.value)}
                placeholder="Building apps across Python, C++, and TypeScript..."
              />
            </label>

            <div className="profile-actions-row">
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving
                  ? "Saving..."
                  : mode === "edit"
                  ? "Save Changes"
                  : "Create Profile"}
              </button>
              {activeProfile && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => setMode("view")}
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        )}
          </>
        )}
      </div>
    </div>
  );
}
