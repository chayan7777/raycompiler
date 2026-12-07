import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Check,
  CheckCheck,
  Copy,
  Eraser,
  Forward,
  ImagePlus,
  Images,
  LogOut,
  MessageSquare,
  Mic,
  MoreHorizontal,
  MoreVertical,
  Pencil,
  Pin,
  Plus,
  Reply,
  Search,
  Send,
  ShieldCheck,
  Square,
  Trash2,
  UserMinus,
  UserPlus,
  Users,
  X,
} from "lucide-react";
import {
  addGroupMembers,
  clearChatMessages,
  createGroupChat,
  deleteChatRoom,
  editChatMessage,
  fetchChatMessages,
  fetchChatRooms,
  forwardChatMessage,
  leaveGroupChat,
  openDirectChat,
  removeGroupMember,
  searchUsersByUsername,
  sendChatMessage,
  togglePinChatMessage,
  togglePinChatRoom,
  unsendChatMessage,
} from "../api";
import type {
  ChatMessage,
  ChatRoomSummary,
  FriendEntry,
  UserProfile,
  UserSearchResult,
} from "../types";
import {
  blobToDataUrl,
  readDeviceAudioAsDataUrl,
  readDeviceImageAsDataUrl,
} from "../utils/imageUpload";
import { AvatarBadge } from "./AvatarBadge";
import {
  LiveVoiceVisualizer,
  VoiceMessagePlayer,
} from "./VoiceMessageVisualizer";

interface FriendsChatPanelProps {
  activeProfile: UserProfile;
  friends: FriendEntry[];
  initialRoomId?: string | null;
  onNotificationsChanged?: () => void;
}

export function FriendsChatPanel({
  activeProfile,
  friends,
  initialRoomId = null,
  onNotificationsChanged,
}: FriendsChatPanelProps) {
  const [rooms, setRooms] = useState<ChatRoomSummary[]>([]);
  const [selectedRoomId, setSelectedRoomId] = useState<string | null>(initialRoomId);
  const [activeRoom, setActiveRoom] = useState<ChatRoomSummary | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingRooms, setLoadingRooms] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showGroupModal, setShowGroupModal] = useState(false);
  const [groupName, setGroupName] = useState("");
  const [selectedFriendIds, setSelectedFriendIds] = useState<string[]>([]);
  const [creatingGroup, setCreatingGroup] = useState(false);

  const [pendingMedia, setPendingMedia] = useState<{
    type: "image" | "voice";
    url: string;
    label: string;
  } | null>(null);
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSec, setRecordingSec] = useState(0);
  const [recordingStream, setRecordingStream] = useState<MediaStream | null>(null);
  const [previewImageSrc, setPreviewImageSrc] = useState<string | null>(null);
  const [showMembersModal, setShowMembersModal] = useState(false);
  const [memberSearchQuery, setMemberSearchQuery] = useState("");
  const [memberSearchResults, setMemberSearchResults] = useState<UserSearchResult[]>([]);
  const [searchingMembers, setSearchingMembers] = useState(false);
  const [memberBusyId, setMemberBusyId] = useState<string | null>(null);
  const [memberModalError, setMemberModalError] = useState<string | null>(null);

  const [replyingTo, setReplyingTo] = useState<ChatMessage | null>(null);
  const [editingMsg, setEditingMsg] = useState<ChatMessage | null>(null);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);
  const [busyMsgId, setBusyMsgId] = useState<string | null>(null);
  const [forwardSourceMsg, setForwardSourceMsg] = useState<ChatMessage | null>(null);
  const [forwardRoomIds, setForwardRoomIds] = useState<string[]>([]);
  const [forwardFriendIds, setForwardFriendIds] = useState<string[]>([]);
  const [forwarding, setForwarding] = useState(false);
  const [forwardError, setForwardError] = useState<string | null>(null);
  const [roomToDelete, setRoomToDelete] = useState<ChatRoomSummary | null>(null);
  const [deletingChat, setDeletingChat] = useState(false);
  const [showClearChatConfirm, setShowClearChatConfirm] = useState(false);
  const [clearingChat, setClearingChat] = useState(false);
  const [showLeaveGroupConfirm, setShowLeaveGroupConfirm] = useState(false);
  const [leavingGroup, setLeavingGroup] = useState(false);
  const [openMenuMsgId, setOpenMenuMsgId] = useState<string | null>(null);
  const [openRoomMenuId, setOpenRoomMenuId] = useState<string | null>(null);
  const [openHeaderMenu, setOpenHeaderMenu] = useState(false);
  const [showMediaSection, setShowMediaSection] = useState(false);
  const [pinnedBannerIndex, setPinnedBannerIndex] = useState(0);

  const threadEndRef = useRef<HTMLDivElement | null>(null);
  const chatInputRef = useRef<HTMLInputElement | null>(null);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const audioInputRef = useRef<HTMLInputElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const recordTimerRef = useRef<number | null>(null);
  const recordChunksRef = useRef<Blob[]>([]);
  const recordDurationRef = useRef(0);

  useEffect(() => {
    if (initialRoomId) {
      setSelectedRoomId(initialRoomId);
    }
  }, [initialRoomId]);

  const loadRooms = useCallback(async () => {
    try {
      const list = await fetchChatRooms();
      setRooms(list);
      setSelectedRoomId((prev) => prev ?? (list[0]?.id ?? null));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load chats.");
    } finally {
      setLoadingRooms(false);
    }
  }, []);

  const loadMessages = useCallback(async (roomId: string) => {
    try {
      const data = await fetchChatMessages(roomId);
      setActiveRoom(data.room);
      setMessages(data.messages);
      onNotificationsChanged?.();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not load messages.";
      if (msg.toLowerCase().includes("not found")) {
        setSelectedRoomId(null);
        setActiveRoom(null);
        setMessages([]);
        void loadRooms();
        onNotificationsChanged?.();
      } else {
        setError(msg);
      }
    }
  }, [loadRooms, onNotificationsChanged]);

  useEffect(() => {
    if (!openMenuMsgId && !openRoomMenuId && !openHeaderMenu) return;
    const handleOutside = (ev: MouseEvent) => {
      const target = ev.target as HTMLElement | null;
      if (openMenuMsgId && !target?.closest(".chat-msg-more-wrap")) {
        setOpenMenuMsgId(null);
      }
      if (openRoomMenuId && !target?.closest(".chat-room-more-wrap")) {
        setOpenRoomMenuId(null);
      }
      if (openHeaderMenu && !target?.closest(".chat-header-more-wrap")) {
        setOpenHeaderMenu(false);
      }
    };
    const handleKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        setOpenMenuMsgId(null);
        setOpenRoomMenuId(null);
        setOpenHeaderMenu(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, [openMenuMsgId, openRoomMenuId, openHeaderMenu]);

  useEffect(() => {
    void loadRooms();
  }, [loadRooms]);

  useEffect(() => {
    setShowMediaSection(false);
    setOpenMenuMsgId(null);
    setPinnedBannerIndex(0);
  }, [selectedRoomId]);

  useEffect(() => {
    if (!selectedRoomId) {
      setActiveRoom(null);
      setMessages([]);
      return;
    }
    void loadMessages(selectedRoomId);
    const interval = setInterval(() => {
      void loadMessages(selectedRoomId);
      void loadRooms();
    }, 2000);
    return () => clearInterval(interval);
  }, [selectedRoomId, loadMessages, loadRooms]);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, selectedRoomId]);

  const handleStartDirectChat = async (friendId: string) => {
    if (!friendId) return;
    setError(null);
    try {
      const res = await openDirectChat(friendId);
      setRooms(res.rooms);
      setSelectedRoomId(res.room.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start chat.");
    }
  };

  const toggleGroupMember = (friendId: string) => {
    setSelectedFriendIds((prev) =>
      prev.includes(friendId)
        ? prev.filter((id) => id !== friendId)
        : [...prev, friendId]
    );
  };

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!groupName.trim()) {
      setError("Please enter a group chat name.");
      return;
    }
    if (selectedFriendIds.length === 0) {
      setError("Select at least one friend for the group chat.");
      return;
    }
    setCreatingGroup(true);
    setError(null);
    try {
      const res = await createGroupChat(groupName.trim(), selectedFriendIds);
      setRooms(res.rooms);
      setSelectedRoomId(res.room.id);
      setShowGroupModal(false);
      setGroupName("");
      setSelectedFriendIds([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create group chat.");
    } finally {
      setCreatingGroup(false);
    }
  };

  const cleanupRecorder = useCallback(() => {
    if (recordTimerRef.current !== null) {
      window.clearInterval(recordTimerRef.current);
      recordTimerRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => track.stop());
      mediaStreamRef.current = null;
    }
    mediaRecorderRef.current = null;
    recordChunksRef.current = [];
    setRecordingStream(null);
    setIsRecording(false);
    setRecordingSec(0);
  }, []);

  useEffect(() => {
    return () => {
      cleanupRecorder();
    };
  }, [cleanupRecorder]);

  const handleChatImageSelected = async (file?: File | null) => {
    if (!file) return;
    setError(null);
    try {
      const url = await readDeviceImageAsDataUrl(file, 1280);
      setPendingMedia({ type: "image", url, label: file.name || "Photo" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load selected image.");
    } finally {
      if (imageInputRef.current) imageInputRef.current.value = "";
    }
  };

  const handleChatAudioFileSelected = async (file?: File | null) => {
    if (!file) return;
    setError(null);
    try {
      const url = await readDeviceAudioAsDataUrl(file);
      setPendingMedia({ type: "voice", url, label: file.name || "Voice message" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load audio file.");
    } finally {
      if (audioInputRef.current) audioInputRef.current.value = "";
    }
  };

  const handleStartVoiceRecord = async () => {
    if (isRecording) {
      mediaRecorderRef.current?.stop();
      return;
    }
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      audioInputRef.current?.click();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mediaStreamRef.current = stream;
      setRecordingStream(stream);
      recordChunksRef.current = [];
      recordDurationRef.current = 0;
      const mimeCandidate = MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : MediaRecorder.isTypeSupported("audio/mp4")
        ? "audio/mp4"
        : "";
      const recorder = mimeCandidate
        ? new MediaRecorder(stream, { mimeType: mimeCandidate })
        : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) {
          recordChunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = () => {
        const chunks = [...recordChunksRef.current];
        const sec = recordDurationRef.current;
        const mime = recorder.mimeType || "audio/webm";
        cleanupRecorder();
        if (chunks.length === 0) return;
        const blob = new Blob(chunks, { type: mime });
        void blobToDataUrl(blob)
          .then((url) => {
            const mins = Math.floor(sec / 60);
            const rem = String(sec % 60).padStart(2, "0");
            setPendingMedia({
              type: "voice",
              url,
              label: `Voice message (${mins}:${rem})`,
            });
          })
          .catch(() => setError("Could not save voice recording."));
      };

      recorder.start();
      setIsRecording(true);
      setRecordingSec(0);
      recordTimerRef.current = window.setInterval(() => {
        recordDurationRef.current += 1;
        setRecordingSec(recordDurationRef.current);
      }, 1000);
    } catch {
      cleanupRecorder();
      setError("Microphone unavailable or permission denied — you can still pick an audio file.");
      audioInputRef.current?.click();
    }
  };

  const handleSendMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRoomId || sending) return;
    const text = draft.trim();

    if (editingMsg) {
      if ((editingMsg.message_type ?? "text") === "text" && !text) {
        setError("Edited message cannot be empty.");
        return;
      }
      setSending(true);
      setError(null);
      try {
        const { message } = await editChatMessage(selectedRoomId, editingMsg.id, text);
        setMessages((prev) =>
          prev.map((item) => (item.id === message.id ? message : item))
        );
        setEditingMsg(null);
        setDraft("");
        void loadRooms();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not edit message.");
      } finally {
        setSending(false);
      }
      return;
    }

    if (!pendingMedia && !text) return;

    setSending(true);
    setError(null);
    try {
      const { message } = pendingMedia
        ? await sendChatMessage(selectedRoomId, text, {
            messageType: pendingMedia.type,
            mediaUrl: pendingMedia.url,
            replyToId: replyingTo?.id,
          })
        : await sendChatMessage(selectedRoomId, text, {
            replyToId: replyingTo?.id,
          });
      setMessages((prev) => [...prev, message]);
      setDraft("");
      setPendingMedia(null);
      setReplyingTo(null);
      void loadRooms();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send message.");
    } finally {
      setSending(false);
    }
  };

  const handleCopyMessage = async (msg: ChatMessage) => {
    const value = (msg.content || "").trim();
    if (!value) return;
    let copied = false;
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(value);
        copied = true;
      } catch {
        copied = false;
      }
    }
    if (!copied) {
      try {
        const ta = document.createElement("textarea");
        ta.value = value;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        copied = document.execCommand("copy");
        document.body.removeChild(ta);
      } catch {
        copied = false;
      }
    }
    if (copied) {
      setCopiedMsgId(msg.id);
      window.setTimeout(() => {
        setCopiedMsgId((curr) => (curr === msg.id ? null : curr));
      }, 1500);
    } else {
      setError("Could not copy message to clipboard.");
    }
  };

  const handleUnsendMessage = async (msg: ChatMessage) => {
    if (!selectedRoomId || busyMsgId) return;
    setBusyMsgId(msg.id);
    setError(null);
    try {
      const res = await unsendChatMessage(selectedRoomId, msg.id);
      setMessages(res.messages);
      if (res.room) setActiveRoom(res.room);
      setRooms(res.rooms);
      if (editingMsg?.id === msg.id) {
        setEditingMsg(null);
        setDraft("");
      }
      if (replyingTo?.id === msg.id) {
        setReplyingTo(null);
      }
      onNotificationsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not unsend message.");
    } finally {
      setBusyMsgId(null);
    }
  };

  const openForwardDialog = (msg: ChatMessage) => {
    setForwardSourceMsg(msg);
    setForwardRoomIds([]);
    setForwardFriendIds([]);
    setForwardError(null);
  };

  const handleSubmitForward = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!forwardSourceMsg || forwarding) return;
    if (forwardRoomIds.length === 0 && forwardFriendIds.length === 0) {
      setForwardError("Select at least one chat or friend.");
      return;
    }
    setForwarding(true);
    setForwardError(null);
    try {
      const res = await forwardChatMessage(forwardSourceMsg.id, {
        targetRoomIds: forwardRoomIds,
        targetFriendIds: forwardFriendIds,
      });
      setRooms(res.rooms);
      if (selectedRoomId) {
        void loadMessages(selectedRoomId);
      }
      setForwardSourceMsg(null);
      setForwardRoomIds([]);
      setForwardFriendIds([]);
    } catch (err) {
      setForwardError(err instanceof Error ? err.message : "Could not forward message.");
    } finally {
      setForwarding(false);
    }
  };

  const handleConfirmDeleteChat = async () => {
    if (!roomToDelete || deletingChat) return;
    const targetId = roomToDelete.id;
    setDeletingChat(true);
    setError(null);
    try {
      const res = await deleteChatRoom(targetId);
      setRooms(res.rooms);
      setRoomToDelete(null);
      if (selectedRoomId === targetId || activeRoom?.id === targetId) {
        setReplyingTo(null);
        setEditingMsg(null);
        setPendingMedia(null);
        setDraft("");
        setMessages([]);
        setActiveRoom(null);
        setSelectedRoomId(res.rooms[0]?.id ?? null);
      }
      onNotificationsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete whole chat.");
    } finally {
      setDeletingChat(false);
    }
  };

  const handleConfirmClearChat = async () => {
    if (!activeRoom || clearingChat) return;
    setClearingChat(true);
    setError(null);
    try {
      const res = await clearChatMessages(activeRoom.id);
      setRooms(res.rooms);
      if (res.room) {
        setActiveRoom(res.room);
      }
      setMessages(res.messages);
      setShowClearChatConfirm(false);
      setShowMediaSection(false);
      setReplyingTo(null);
      setEditingMsg(null);
      setPendingMedia(null);
      onNotificationsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not clear chat messages.");
    } finally {
      setClearingChat(false);
    }
  };

  const handleConfirmLeaveGroup = async () => {
    if (!activeRoom || !activeRoom.is_group || leavingGroup) return;
    setLeavingGroup(true);
    setError(null);
    try {
      const res = await leaveGroupChat(activeRoom.id);
      setRooms(res.rooms);
      setShowLeaveGroupConfirm(false);
      setShowMembersModal(false);
      setReplyingTo(null);
      setEditingMsg(null);
      setPendingMedia(null);
      setDraft("");
      setMessages([]);
      setActiveRoom(null);
      setSelectedRoomId(res.rooms[0]?.id ?? null);
      onNotificationsChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not leave group chat.");
    } finally {
      setLeavingGroup(false);
    }
  };

  const scrollToMessage = (messageId: string) => {
    const el = document.querySelector(`[data-msg-id="${messageId}"]`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      el.classList.add("chat-bubble-flash");
      window.setTimeout(() => el.classList.remove("chat-bubble-flash"), 1100);
    }
  };

  const handleTogglePinRoom = async (roomId: string) => {
    setError(null);
    try {
      const res = await togglePinChatRoom(roomId);
      setRooms(res.rooms);
      if (activeRoom?.id === roomId) {
        setActiveRoom(res.room);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update pinned chat.");
    }
  };

  const handleTogglePinMessage = async (msg: ChatMessage) => {
    if (!selectedRoomId || busyMsgId) return;
    setBusyMsgId(msg.id);
    setError(null);
    try {
      const res = await togglePinChatMessage(selectedRoomId, msg.id);
      setMessages(res.messages);
      if (res.room) setActiveRoom(res.room);
      setPinnedBannerIndex(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not pin message.");
    } finally {
      setBusyMsgId(null);
    }
  };

  const formatTime = (iso: string) => {
    const parsed = new Date(iso);
    if (Number.isNaN(parsed.getTime())) return "";
    return parsed.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  };

  return (
    <div className="chat-shell">
      <aside className="chat-sidebar" aria-label="Conversations">
        <div className="chat-sidebar-actions">
          <button
            type="button"
            className="btn btn-primary"
            style={{ width: "100%", justifyContent: "center" }}
            onClick={() => {
              setError(null);
              setShowGroupModal(true);
            }}
            disabled={friends.length === 0}
            title={friends.length === 0 ? "Add friends first to create a group chat" : "Create Group Chat"}
          >
            <Plus size={15} />
            Create Group Chat
          </button>

          {friends.length > 0 && (
            <select
              className="lang-select"
              style={{ width: "100%" }}
              value=""
              onChange={(e) => {
                if (e.target.value) void handleStartDirectChat(e.target.value);
              }}
              aria-label="Message a friend"
            >
              <option value="">+ Message a friend...</option>
              {friends.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} (@{f.username})
                </option>
              ))}
            </select>
          )}
        </div>

        <div className="chat-rooms-list">
          {loadingRooms ? (
            <div className="chat-empty-hint">Loading chats...</div>
          ) : rooms.length === 0 ? (
            <div className="chat-empty-hint">
              {friends.length === 0
                ? "Add friends first to start chatting."
                : "No conversations yet. Pick a friend above or create a group chat!"}
            </div>
          ) : (
            rooms.map((room, roomIdx) => {
              const isSelected = room.id === selectedRoomId;
              const isRoomMenuOpen = openRoomMenuId === room.id;
              const openRoomUp = rooms.length > 2 && roomIdx >= rooms.length - 1;
              const otherMember = !room.is_group
                ? room.members.find((m) => m.id !== activeProfile.id)
                : null;
              return (
                <div
                  key={room.id}
                  className={`chat-room-row ${isSelected ? "active" : ""} ${room.is_pinned ? "pinned" : ""} ${isRoomMenuOpen ? "menu-open" : ""}`}
                >
                  <button
                    type="button"
                    className={`chat-room-item ${isSelected ? "active" : ""}`}
                    onClick={() => {
                      setSelectedRoomId(room.id);
                      setReplyingTo(null);
                      setEditingMsg(null);
                      setRoomToDelete(null);
                      setShowLeaveGroupConfirm(false);
                      setOpenMenuMsgId(null);
                      setOpenRoomMenuId(null);
                    }}
                  >
                    {room.is_group ? (
                      <div className="chat-room-avatar">
                        <Users size={16} />
                      </div>
                    ) : (
                      <AvatarBadge
                        name={otherMember?.name ?? room.name}
                        avatarColor={otherMember?.avatar_color}
                        avatarImage={otherMember?.avatar_image}
                        className="chat-room-avatar"
                      />
                    )}
                    <div className="chat-room-meta">
                      <div className="chat-room-title-row">
                        <span className="chat-room-name">{room.name}</span>
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                          {room.is_pinned && (
                            <span className="chat-room-pin-badge" title="Pinned chat">
                              <Pin size={11} />
                            </span>
                          )}
                          {room.is_group && (
                            <span className="mini-tag" style={{ fontSize: "0.66rem", padding: "1px 6px" }}>
                              {room.members.length}
                            </span>
                          )}
                          {(room.unread_count ?? 0) > 0 && (
                            <span
                              className="chat-room-unread-pill"
                              aria-label={`${room.unread_count} unread messages`}
                            >
                              <span className="chat-room-unread-dot" />
                              {room.unread_count}
                            </span>
                          )}
                        </span>
                      </div>
                      <div className="chat-room-preview">
                        {room.last_message ? (
                          <span className="chat-preview-line">
                            {room.last_message.sender_id === activeProfile.id && (
                              <span
                                className={`chat-preview-receipt ${
                                  room.last_message.status === "seen" ? "seen" : "sent"
                                }`}
                              >
                                {room.last_message.status === "seen" ? (
                                  <CheckCheck size={12} />
                                ) : (
                                  <Check size={12} />
                                )}
                              </span>
                            )}
                            <span>
                              {room.last_message.sender_username
                                ? `@${room.last_message.sender_username}: `
                                : ""}
                              {room.last_message.content ||
                                (room.last_message.message_type === "image"
                                  ? "Photo"
                                  : room.last_message.message_type === "voice"
                                  ? "Voice message"
                                  : "")}
                            </span>
                          </span>
                        ) : room.is_group ? (
                          `${room.members.map((m) => `@${m.username}`).join(", ")}`
                        ) : (
                          `@${otherMember?.username ?? ""}`
                        )}
                      </div>
                    </div>
                  </button>
                  <div className="chat-room-more-wrap">
                    <button
                      type="button"
                      className={`chat-room-more-btn ${isRoomMenuOpen ? "active" : ""}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setOpenMenuMsgId(null);
                        setOpenRoomMenuId((curr) => (curr === room.id ? null : room.id));
                      }}
                      title="Chat options"
                      aria-label="Chat options"
                      aria-expanded={isRoomMenuOpen}
                    >
                      <MoreHorizontal size={15} />
                    </button>
                    {isRoomMenuOpen && (
                      <div
                        className={`chat-room-menu ${openRoomUp ? "up" : ""}`}
                        role="menu"
                      >
                        <button
                          type="button"
                          role="menuitem"
                          className="chat-msg-menu-item"
                          onClick={() => {
                            setOpenRoomMenuId(null);
                            void handleTogglePinRoom(room.id);
                          }}
                        >
                          <Pin size={14} />
                          <span>{room.is_pinned ? "Unpin" : "Pin"}</span>
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          className="chat-msg-menu-item danger"
                          onClick={() => {
                            setOpenRoomMenuId(null);
                            setRoomToDelete(room);
                          }}
                        >
                          <Trash2 size={14} />
                          <span>Delete</span>
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </aside>

      <section className="chat-thread-pane" aria-label="Chat messages">
        {error && (
          <div className="profile-error" style={{ margin: 12 }}>
            {error}
          </div>
        )}

        {!activeRoom ? (
          <div className="chat-placeholder">
            <MessageSquare size={36} color="var(--accent-cyan)" />
            <h3 style={{ margin: "10px 0 6px" }}>Friends &amp; Group Chat</h3>
            <p style={{ margin: 0, color: "var(--text-secondary)", maxWidth: 380 }}>
              Select a conversation on the left, message a friend directly, or create a
              group chat to collaborate on code together.
            </p>
          </div>
        ) : (
          <>
            {(() => {
              const uploadedImages = messages
                .filter((m) => m.message_type === "image" && Boolean(m.media_url))
                .slice()
                .reverse();
              const pinnedMessages = messages
                .filter((m) => Boolean(m.is_pinned))
                .slice()
                .sort((a, b) => (b.pinned_at || "").localeCompare(a.pinned_at || ""));
              const activePinMsg =
                pinnedMessages.length > 0
                  ? pinnedMessages[pinnedBannerIndex % pinnedMessages.length]
                  : null;
              return (
                <>
                  <div className="chat-thread-header">
                    <div>
                      <div style={{ fontWeight: 700, fontSize: "1rem" }}>{activeRoom.name}</div>
                      <div style={{ fontSize: "0.78rem", color: "var(--text-secondary)" }}>
                        {activeRoom.is_group
                          ? `Group • ${activeRoom.members.map((m) => `@${m.username}`).join(", ")}`
                          : "Direct Chat"}
                      </div>
                    </div>
                    <div className="chat-thread-header-actions">
                      {activeRoom.is_group && (
                        <button
                          type="button"
                          className="tech-tag tech-tag-violet group-members-trigger"
                          onClick={() => {
                            setOpenHeaderMenu(false);
                            setMemberModalError(null);
                            setMemberSearchQuery("");
                            setMemberSearchResults([]);
                            setShowMembersModal(true);
                          }}
                          title="See group people list, add people, or manage members"
                        >
                          <Users size={12} />
                          <span>{activeRoom.members.length} People</span>
                        </button>
                      )}
                      <div className="chat-header-more-wrap">
                        <button
                          type="button"
                          className={`chat-header-more-btn ${openHeaderMenu ? "active" : ""}`}
                          onClick={() => {
                            setOpenMenuMsgId(null);
                            setOpenRoomMenuId(null);
                            setOpenHeaderMenu((prev) => !prev);
                          }}
                          title="Chat options"
                          aria-label="Chat header options"
                          aria-expanded={openHeaderMenu}
                        >
                          <MoreVertical size={16} />
                        </button>
                        {openHeaderMenu && (
                          <div className="chat-header-menu" role="menu">
                            <button
                              type="button"
                              role="menuitem"
                              className="chat-msg-menu-item"
                              onClick={() => {
                                setOpenHeaderMenu(false);
                                setShowMediaSection((prev) => !prev);
                              }}
                            >
                              <Images size={14} />
                              <span>
                                {showMediaSection
                                  ? "Back to Chat"
                                  : `Media${uploadedImages.length > 0 ? ` (${uploadedImages.length})` : ""}`}
                              </span>
                            </button>
                            <button
                              type="button"
                              role="menuitem"
                              className="chat-msg-menu-item danger"
                              onClick={() => {
                                setOpenHeaderMenu(false);
                                setShowClearChatConfirm(true);
                              }}
                            >
                              <Eraser size={14} />
                              <span>Clear Chat</span>
                            </button>
                            {activeRoom.is_group && (
                              <button
                                type="button"
                                role="menuitem"
                                className="chat-msg-menu-item danger"
                                onClick={() => {
                                  setOpenHeaderMenu(false);
                                  setShowLeaveGroupConfirm(true);
                                }}
                              >
                                <LogOut size={14} />
                                <span>Leave Group Chat</span>
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>

                  {!showMediaSection && activePinMsg && (
                    <div className="chat-pinned-bar" role="region" aria-label="Pinned messages">
                      <button
                        type="button"
                        className="chat-pinned-jump"
                        onClick={() => {
                          scrollToMessage(activePinMsg.id);
                          if (pinnedMessages.length > 1) {
                            setPinnedBannerIndex((i) => (i + 1) % pinnedMessages.length);
                          }
                        }}
                        title="Jump to pinned message"
                      >
                        <Pin size={14} color="#fbbf24" />
                        {activePinMsg.message_type === "image" && activePinMsg.media_url && (
                          <img
                            src={activePinMsg.media_url}
                            alt="Pinned photo"
                            className="chat-pinned-thumb"
                          />
                        )}
                        <div className="chat-pinned-text-wrap">
                          <div className="chat-pinned-label">
                            Pinned{" "}
                            {activePinMsg.message_type === "voice"
                              ? "Voice Message"
                              : activePinMsg.message_type === "image"
                              ? "Photo"
                              : "Message"}
                            {pinnedMessages.length > 1
                              ? ` (${(pinnedBannerIndex % pinnedMessages.length) + 1}/${pinnedMessages.length})`
                              : ""}
                          </div>
                          <div className="chat-pinned-snippet">
                            {activePinMsg.sender_name}:{" "}
                            {activePinMsg.content ||
                              (activePinMsg.message_type === "voice"
                                ? "Voice note"
                                : activePinMsg.message_type === "image"
                                ? "Uploaded photo"
                                : "")}
                          </div>
                        </div>
                      </button>
                      <button
                        type="button"
                        className="chat-pinned-unpin-btn"
                        onClick={() => void handleTogglePinMessage(activePinMsg)}
                        title="Unpin message"
                        aria-label="Unpin message"
                      >
                        <X size={13} />
                      </button>
                    </div>
                  )}

                  {showMediaSection ? (
                    <div className="chat-media-section" role="region" aria-label="Uploaded chat images">
                      <div className="chat-media-section-bar">
                        <div className="chat-media-section-title">
                          <Images size={15} color="var(--accent-cyan)" />
                          <span>Uploaded Images ({uploadedImages.length})</span>
                        </div>
                        <button
                          type="button"
                          className="btn"
                          style={{ padding: "5px 10px", fontSize: "0.78rem" }}
                          onClick={() => setShowMediaSection(false)}
                        >
                          <ArrowLeft size={13} />
                          Back to Chat
                        </button>
                      </div>

                      {uploadedImages.length === 0 ? (
                        <div className="chat-media-empty">
                          <Images size={34} color="var(--accent-cyan)" />
                          <p style={{ margin: "10px 0 4px", fontWeight: 600 }}>
                            No uploaded images yet
                          </p>
                          <span style={{ color: "var(--text-secondary)", fontSize: "0.84rem" }}>
                            Photos shared in this conversation will appear here.
                          </span>
                        </div>
                      ) : (
                        <div className="chat-media-grid">
                          {uploadedImages.map((imgMsg) => {
                            const isMine = imgMsg.sender_id === activeProfile.id;
                            return (
                              <div key={imgMsg.id} className="chat-media-card">
                                <button
                                  type="button"
                                  className="chat-media-card-thumb-btn"
                                  onClick={() => setPreviewImageSrc(imgMsg.media_url!)}
                                  title="Open full photo"
                                >
                                  <img
                                    src={imgMsg.media_url}
                                    alt={imgMsg.content || "Uploaded chat photo"}
                                    className="chat-media-card-img"
                                  />
                                </button>
                                <div className="chat-media-card-meta">
                                  <div className="chat-media-card-row">
                                    <strong>{isMine ? "You" : imgMsg.sender_name}</strong>
                                    <span>{formatTime(imgMsg.created_at)}</span>
                                  </div>
                                  {imgMsg.content && (
                                    <div className="chat-media-card-caption">
                                      {imgMsg.content}
                                    </div>
                                  )}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="chat-messages-scroll">
              {messages.length === 0 ? (
                <div className="chat-empty-hint" style={{ padding: 24 }}>
                  No messages yet. Say hello!
                </div>
              ) : (
                messages.map((msg, msgIdx) => {
                  const isMine = msg.sender_id === activeProfile.id;
                  const canCopy = Boolean((msg.content || "").trim());
                  const canEdit = isMine && ((msg.message_type ?? "text") === "text" || canCopy);
                  const isEditingThis = editingMsg?.id === msg.id;
                  const isMenuOpen = openMenuMsgId === msg.id;
                  const openMenuUp = messages.length > 1 && msgIdx >= messages.length - 1;
                  return (
                    <div
                      key={msg.id}
                      data-msg-id={msg.id}
                      className={`chat-bubble-row ${isMine ? "mine" : "theirs"} ${isEditingThis ? "is-editing" : ""} ${isMenuOpen ? "menu-open" : ""}`}
                    >
                      {!isMine && (
                        <div className="chat-sender-label" style={{ color: msg.sender_color }}>
                          {msg.sender_name} (@{msg.sender_username})
                        </div>
                      )}
                      <div className={`chat-bubble-stage ${isMine ? "mine" : "theirs"}`}>
                        <div className={`chat-bubble ${isMine ? "mine" : "theirs"} ${(msg.message_type && msg.message_type !== "text") || msg.reply_to_id || msg.is_forwarded || msg.is_pinned ? "has-media" : ""}`}>
                          {msg.is_pinned && (
                            <div className="chat-pinned-badge">
                              <Pin size={11} />
                              <span>Pinned</span>
                            </div>
                          )}
                          {msg.is_forwarded && (
                            <div className="chat-forwarded-tag">
                              <Forward size={11} />
                              <span>Forwarded</span>
                            </div>
                          )}
                          {msg.reply_to_id && (
                            <button
                              type="button"
                              className={`chat-reply-quote ${isMine ? "mine" : "theirs"}`}
                              onClick={() => scrollToMessage(msg.reply_to_id!)}
                              title="Jump to replied message"
                            >
                              <span className="chat-reply-quote-author">
                                {msg.reply_to_sender || "Message"}
                              </span>
                              <span className="chat-reply-quote-text">
                                {msg.reply_to_content ||
                                  (msg.reply_to_type === "voice"
                                    ? "Voice message"
                                    : msg.reply_to_type === "image"
                                    ? "Photo"
                                    : "Message")}
                              </span>
                            </button>
                          )}
                          {msg.message_type === "image" && msg.media_url && (
                            <button
                              type="button"
                              className="chat-media-img-trigger"
                              onClick={() => setPreviewImageSrc(msg.media_url!)}
                              title="View full image"
                            >
                              <img
                                src={msg.media_url}
                                alt={msg.content || "Shared photo"}
                                className="chat-media-image"
                              />
                            </button>
                          )}
                          {msg.message_type === "voice" && msg.media_url && (
                            <div className="chat-voice-box">
                              <VoiceMessagePlayer
                                src={msg.media_url}
                                variant={isMine ? "mine" : "theirs"}
                              />
                            </div>
                          )}
                          {msg.content && <span>{msg.content}</span>}
                          <span className="chat-meta-row">
                            <span className="chat-time">
                              {formatTime(msg.created_at)}
                              {msg.is_edited ? " • Edited" : ""}
                            </span>
                            {isMine && (
                              <span
                                className={`chat-receipt-badge ${
                                  msg.status === "seen" ? "seen" : "sent"
                                }`}
                                title={
                                  msg.status === "seen" && msg.seen_by && msg.seen_by.length > 0
                                    ? `Seen by ${msg.seen_by.join(", ")}`
                                    : "Sent"
                                }
                              >
                                {msg.status === "seen" ? (
                                  <>
                                    <CheckCheck size={13} />
                                    <span>
                                      {activeRoom.is_group && msg.seen_by && msg.seen_by.length > 1
                                        ? `Seen (${msg.seen_by.length})`
                                        : "Seen"}
                                    </span>
                                  </>
                                ) : (
                                  <>
                                    <Check size={12} />
                                    <span>Sent</span>
                                  </>
                                )}
                              </span>
                            )}
                          </span>
                        </div>

                        <div className={`chat-side-actions ${isMine ? "mine" : "theirs"}`}>
                          <button
                            type="button"
                            className="chat-side-icon-btn"
                            onClick={() => {
                              setOpenMenuMsgId(null);
                              setEditingMsg(null);
                              setReplyingTo(msg);
                              window.setTimeout(() => chatInputRef.current?.focus(), 0);
                            }}
                            title="Reply"
                            aria-label="Reply"
                          >
                            <Reply size={14} />
                          </button>
                          <div className="chat-msg-more-wrap">
                            <button
                              type="button"
                              className={`chat-side-icon-btn ${isMenuOpen ? "active" : ""}`}
                              onClick={() =>
                                setOpenMenuMsgId((curr) => (curr === msg.id ? null : msg.id))
                              }
                              title="More options"
                              aria-label="More options"
                              aria-expanded={isMenuOpen}
                            >
                              <MoreHorizontal size={15} />
                            </button>
                            {isMenuOpen && (
                              <div
                                className={`chat-msg-menu ${isMine ? "mine" : "theirs"} ${openMenuUp ? "up" : ""}`}
                                role="menu"
                              >
                                <button
                                  type="button"
                                  role="menuitem"
                                  className="chat-msg-menu-item"
                                  onClick={() => {
                                    setOpenMenuMsgId(null);
                                    void handleTogglePinMessage(msg);
                                  }}
                                >
                                  <Pin size={14} />
                                  <span>{msg.is_pinned ? "Unpin" : "Pin"}</span>
                                </button>
                                <button
                                  type="button"
                                  role="menuitem"
                                  className="chat-msg-menu-item"
                                  onClick={() => {
                                    setOpenMenuMsgId(null);
                                    openForwardDialog(msg);
                                  }}
                                >
                                  <Forward size={14} />
                                  <span>Forward</span>
                                </button>
                                {canCopy && (
                                  <button
                                    type="button"
                                    role="menuitem"
                                    className={`chat-msg-menu-item ${copiedMsgId === msg.id ? "copied" : ""}`}
                                    onClick={() => {
                                      void handleCopyMessage(msg);
                                      window.setTimeout(() => setOpenMenuMsgId(null), 350);
                                    }}
                                  >
                                    {copiedMsgId === msg.id ? <Check size={14} /> : <Copy size={14} />}
                                    <span>{copiedMsgId === msg.id ? "Copied" : "Copy"}</span>
                                  </button>
                                )}
                                {canEdit && (
                                  <button
                                    type="button"
                                    role="menuitem"
                                    className="chat-msg-menu-item"
                                    onClick={() => {
                                      setOpenMenuMsgId(null);
                                      setReplyingTo(null);
                                      setPendingMedia(null);
                                      setEditingMsg(msg);
                                      setDraft(msg.content || "");
                                      window.setTimeout(() => chatInputRef.current?.focus(), 0);
                                    }}
                                  >
                                    <Pencil size={14} />
                                    <span>Edit</span>
                                  </button>
                                )}
                                {isMine && (
                                  <button
                                    type="button"
                                    role="menuitem"
                                    className="chat-msg-menu-item danger"
                                    disabled={busyMsgId === msg.id}
                                    onClick={() => {
                                      setOpenMenuMsgId(null);
                                      void handleUnsendMessage(msg);
                                    }}
                                  >
                                    <Trash2 size={14} />
                                    <span>{busyMsgId === msg.id ? "Unsending..." : "Unsend"}</span>
                                  </button>
                                )}
                              </div>
                            )}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
              <div ref={threadEndRef} />
                    </div>
                  )}
                </>
              );
            })()}

            {isRecording && (
              <div className="chat-recording-bar" role="status" aria-live="polite">
                <span className="chat-rec-dot" />
                <span>
                  Recording {Math.floor(recordingSec / 60)}:
                  {String(recordingSec % 60).padStart(2, "0")}
                </span>
                <LiveVoiceVisualizer stream={recordingStream} />
                <div style={{ display: "flex", gap: 6, marginLeft: "auto" }}>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => {
                      recordChunksRef.current = [];
                      cleanupRecorder();
                    }}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => mediaRecorderRef.current?.stop()}
                  >
                    <Square size={13} />
                    Stop &amp; Preview
                  </button>
                </div>
              </div>
            )}

            {pendingMedia && !isRecording && (
              <div className="chat-pending-media-bar">
                {pendingMedia.type === "image" ? (
                  <img
                    src={pendingMedia.url}
                    alt="Pending upload preview"
                    className="chat-pending-thumb"
                  />
                ) : (
                  <div className="chat-pending-voice-preview">
                    <VoiceMessagePlayer src={pendingMedia.url} variant="pending" />
                  </div>
                )}
                <span className="chat-pending-label">{pendingMedia.label}</span>
                <button
                  type="button"
                  className="console-action-btn"
                  onClick={() => setPendingMedia(null)}
                  aria-label="Remove attachment"
                >
                  <X size={14} />
                  Remove
                </button>
              </div>
            )}

            {editingMsg && (
              <div className="chat-context-banner editing" role="status">
                <Pencil size={14} />
                <div className="chat-context-banner-text">
                  <strong>Editing message</strong>
                  <span>{editingMsg.content || "Caption"}</span>
                </div>
                <button
                  type="button"
                  className="console-action-btn"
                  onClick={() => {
                    setEditingMsg(null);
                    setDraft("");
                  }}
                >
                  <X size={13} />
                  Cancel
                </button>
              </div>
            )}

            {replyingTo && !editingMsg && (
              <div className="chat-context-banner replying" role="status">
                <Reply size={14} />
                <div className="chat-context-banner-text">
                  <strong>
                    Replying to {replyingTo.sender_name || `@${replyingTo.sender_username}`}
                  </strong>
                  <span>
                    {replyingTo.content ||
                      (replyingTo.message_type === "voice"
                        ? "Voice message"
                        : replyingTo.message_type === "image"
                        ? "Photo"
                        : "")}
                  </span>
                </div>
                <button
                  type="button"
                  className="console-action-btn"
                  onClick={() => setReplyingTo(null)}
                >
                  <X size={13} />
                  Cancel
                </button>
              </div>
            )}

            <form className="chat-composer" onSubmit={(e) => void handleSendMessage(e)}>
              <input
                ref={imageInputRef}
                type="file"
                accept="image/*"
                className="sr-only-file-input"
                onChange={(e) => void handleChatImageSelected(e.target.files?.[0])}
                aria-label="Choose image to send in chat"
              />
              <input
                ref={audioInputRef}
                type="file"
                accept="audio/*"
                className="sr-only-file-input"
                onChange={(e) => void handleChatAudioFileSelected(e.target.files?.[0])}
                aria-label="Choose voice or audio file to send in chat"
              />
              <button
                type="button"
                className="chat-tool-btn"
                onClick={() => imageInputRef.current?.click()}
                disabled={sending || isRecording || Boolean(editingMsg)}
                title="Send image from device"
                aria-label="Send image"
              >
                <ImagePlus size={17} />
              </button>
              <button
                type="button"
                className={`chat-tool-btn ${isRecording ? "recording" : ""}`}
                onClick={() => void handleStartVoiceRecord()}
                disabled={sending || Boolean(editingMsg)}
                title={isRecording ? "Stop recording voice message" : "Record voice message"}
                aria-label={isRecording ? "Stop voice recording" : "Record voice message"}
              >
                {isRecording ? <Square size={15} /> : <Mic size={17} />}
              </button>
              <input
                ref={chatInputRef}
                type="text"
                className="chat-input"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    if (editingMsg) {
                      setEditingMsg(null);
                      setDraft("");
                    } else if (replyingTo) {
                      setReplyingTo(null);
                    }
                  }
                }}
                placeholder={
                  editingMsg
                    ? "Edit your message..."
                    : pendingMedia
                    ? "Add an optional caption..."
                    : `Message ${activeRoom.name}...`
                }
                aria-label="Chat message"
              />
              <button
                type="submit"
                className="btn btn-primary"
                disabled={
                  editingMsg
                    ? ((editingMsg.message_type ?? "text") === "text" && !draft.trim()) || sending
                    : (!draft.trim() && !pendingMedia) || sending || isRecording
                }
              >
                {editingMsg ? <Check size={15} /> : <Send size={15} />}
                {editingMsg ? "Save" : "Send"}
              </button>
            </form>
          </>
        )}
      </section>

      {previewImageSrc && (
        <div
          className="modal-backdrop plot-lightbox-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Chat image viewer"
          onClick={() => setPreviewImageSrc(null)}
        >
          <div className="plot-lightbox-card" onClick={(e) => e.stopPropagation()}>
            <div className="plot-lightbox-header">
              <div className="plot-lightbox-title">
                <span>Shared Photo</span>
              </div>
              <div className="plot-lightbox-actions">
                <a href={previewImageSrc} download="chat-image.png" className="btn">
                  Download
                </a>
                <button
                  type="button"
                  className="arrow-nav-btn"
                  onClick={() => setPreviewImageSrc(null)}
                  aria-label="Close image viewer"
                >
                  <X size={16} />
                </button>
              </div>
            </div>
            <div className="plot-lightbox-body">
              <img src={previewImageSrc} alt="Shared chat photo" className="plot-lightbox-img" />
            </div>
          </div>
        </div>
      )}

      {showMembersModal && activeRoom?.is_group && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Group people and members"
          onClick={() => setShowMembersModal(false)}
        >
          <div
            className="profile-modal group-members-modal"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="profile-modal-header">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Users size={18} color="var(--accent-violet)" />
                <div>
                  <h2 style={{ margin: 0, fontSize: "1.06rem", fontWeight: 700 }}>
                    {activeRoom.name} — People ({activeRoom.members.length})
                  </h2>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-secondary)" }}>
                    {activeRoom.created_by === activeProfile.id
                      ? "You are the group admin (can remove anyone). Any member can add people."
                      : "Any member can add people. Only the group admin can remove members."}
                  </div>
                </div>
              </div>
              <button
                type="button"
                className="arrow-nav-btn"
                onClick={() => setShowMembersModal(false)}
                aria-label="Close group members dialog"
              >
                <X size={16} />
              </button>
            </div>

            {memberModalError && <div className="profile-error">{memberModalError}</div>}

            <div className="group-people-list" aria-label="Current group members">
              {activeRoom.members.map((member) => {
                const isGroupAdmin = member.id === activeRoom.created_by;
                const amAdmin = activeProfile.id === activeRoom.created_by;
                return (
                  <div key={member.id} className="group-person-row">
                    <div className="group-person-info">
                      <AvatarBadge
                        name={member.name}
                        avatarColor={member.avatar_color}
                        avatarImage={member.avatar_image}
                        className="user-avatar-sm"
                      />
                      <div style={{ minWidth: 0 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                          <strong>{member.name}</strong>
                          {member.id === activeProfile.id && (
                            <span className="mini-tag">You</span>
                          )}
                          {isGroupAdmin && (
                            <span className="tech-tag tech-tag-violet" style={{ padding: "2px 8px", fontSize: "0.7rem" }}>
                              <ShieldCheck size={11} />
                              Group Admin
                            </span>
                          )}
                        </div>
                        <div style={{ fontSize: "0.78rem", color: "var(--accent-cyan)", fontFamily: "var(--font-mono)" }}>
                          @{member.username}
                        </div>
                      </div>
                    </div>

                    {amAdmin && !isGroupAdmin && (
                      <button
                        type="button"
                        className="btn btn-danger"
                        style={{ padding: "6px 10px", fontSize: "0.76rem" }}
                        disabled={memberBusyId === member.id}
                        onClick={async () => {
                          setMemberBusyId(member.id);
                          setMemberModalError(null);
                          try {
                            const res = await removeGroupMember(activeRoom.id, member.id);
                            setActiveRoom(res.room);
                            setRooms(res.rooms);
                          } catch (err) {
                            setMemberModalError(
                              err instanceof Error ? err.message : "Could not remove member."
                            );
                          } finally {
                            setMemberBusyId(null);
                          }
                        }}
                      >
                        <UserMinus size={13} />
                        {memberBusyId === member.id ? "Removing..." : "Remove"}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="group-add-section">
              <div style={{ fontSize: "0.84rem", fontWeight: 700, marginBottom: 8 }}>
                Add People to Group
              </div>
              <form
                className="group-add-search-row"
                onSubmit={async (e) => {
                  e.preventDefault();
                  const clean = memberSearchQuery.trim();
                  if (!clean) return;
                  setSearchingMembers(true);
                  setMemberModalError(null);
                  try {
                    const found = await searchUsersByUsername(clean);
                    setMemberSearchResults(found);
                  } catch (err) {
                    setMemberModalError(
                      err instanceof Error ? err.message : "Search failed."
                    );
                  } finally {
                    setSearchingMembers(false);
                  }
                }}
              >
                <input
                  type="text"
                  className="chat-input"
                  value={memberSearchQuery}
                  onChange={(e) => setMemberSearchQuery(e.target.value)}
                  placeholder="Search or enter @username to add anyone..."
                  aria-label="Search username to add to group"
                />
                <button
                  type="submit"
                  className="btn"
                  disabled={!memberSearchQuery.trim() || searchingMembers}
                >
                  <Search size={14} />
                  {searchingMembers ? "Searching..." : "Search"}
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!memberSearchQuery.trim() || memberBusyId === "__by_username__"}
                  onClick={async () => {
                    const clean = memberSearchQuery.trim();
                    if (!clean) return;
                    setMemberBusyId("__by_username__");
                    setMemberModalError(null);
                    try {
                      const res = await addGroupMembers(activeRoom.id, { username: clean });
                      setActiveRoom(res.room);
                      setRooms(res.rooms);
                      setMemberSearchQuery("");
                      setMemberSearchResults([]);
                    } catch (err) {
                      setMemberModalError(
                        err instanceof Error ? err.message : "Could not add user to group."
                      );
                    } finally {
                      setMemberBusyId(null);
                    }
                  }}
                >
                  <UserPlus size={14} />
                  Add User
                </button>
              </form>

              {(() => {
                const existingIds = new Set(activeRoom.members.map((m) => m.id));
                const searchCandidates = memberSearchResults.filter((u) => !existingIds.has(u.id));
                const friendCandidates = friends.filter((f) => !existingIds.has(f.id));
                const listToShow =
                  searchCandidates.length > 0 ? searchCandidates : friendCandidates;
                if (listToShow.length === 0) return null;
                return (
                  <div className="group-add-candidates">
                    {listToShow.map((cand) => (
                      <div key={cand.id} className="group-person-row">
                        <div className="group-person-info">
                          <AvatarBadge
                            name={cand.name}
                            avatarColor={cand.avatar_color}
                            avatarImage={cand.avatar_image}
                            className="user-avatar-sm"
                          />
                          <div>
                            <strong>{cand.name}</strong>{" "}
                            <span style={{ color: "var(--accent-cyan)", fontFamily: "var(--font-mono)", fontSize: "0.78rem" }}>
                              @{cand.username}
                            </span>
                          </div>
                        </div>
                        <button
                          type="button"
                          className="btn btn-primary"
                          style={{ padding: "6px 10px", fontSize: "0.76rem" }}
                          disabled={memberBusyId === cand.id}
                          onClick={async () => {
                            setMemberBusyId(cand.id);
                            setMemberModalError(null);
                            try {
                              const res = await addGroupMembers(activeRoom.id, { user_ids: [cand.id] });
                              setActiveRoom(res.room);
                              setRooms(res.rooms);
                            } catch (err) {
                              setMemberModalError(
                                err instanceof Error ? err.message : "Could not add member."
                              );
                            } finally {
                              setMemberBusyId(null);
                            }
                          }}
                        >
                          <UserPlus size={13} />
                          {memberBusyId === cand.id ? "Adding..." : "Add"}
                        </button>
                      </div>
                    ))}
                  </div>
                );
              })()}
            </div>

            <div className="profile-actions-row" style={{ marginTop: 14, justifyContent: "space-between" }}>
              <button
                type="button"
                className="chat-leave-room-btn"
                onClick={() => {
                  setShowMembersModal(false);
                  setShowLeaveGroupConfirm(true);
                }}
              >
                <LogOut size={13} />
                Leave Group Chat
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => setShowMembersModal(false)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {showGroupModal && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Create group chat"
          onClick={() => setShowGroupModal(false)}
        >
          <div className="profile-modal" onClick={(e) => e.stopPropagation()}>
            <div className="profile-modal-header">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Users size={18} color="var(--accent-violet)" />
                <h2 style={{ margin: 0, fontSize: "1.08rem", fontWeight: 700 }}>
                  Create Group Chat
                </h2>
              </div>
              <button
                type="button"
                className="arrow-nav-btn"
                onClick={() => setShowGroupModal(false)}
                aria-label="Close group chat dialog"
              >
                <X size={16} />
              </button>
            </div>

            <form className="profile-form" onSubmit={(e) => void handleCreateGroup(e)}>
              <label className="form-field">
                <span>Group Name *</span>
                <input
                  type="text"
                  value={groupName}
                  onChange={(e) => setGroupName(e.target.value)}
                  placeholder="e.g. Python Study Group"
                  required
                />
              </label>

              <div className="form-field">
                <span>Select Friends ({selectedFriendIds.length} selected) *</span>
                <div className="group-members-picker">
                  {friends.map((friend) => {
                    const checked = selectedFriendIds.includes(friend.id);
                    return (
                      <button
                        key={friend.id}
                        type="button"
                        className={`group-member-option ${checked ? "selected" : ""}`}
                        onClick={() => toggleGroupMember(friend.id)}
                      >
                        <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <AvatarBadge
                            name={friend.name}
                            avatarColor={friend.avatar_color}
                            avatarImage={friend.avatar_image}
                            className="user-avatar-sm"
                            style={{ width: 30, height: 30, fontSize: "0.72rem" }}
                          />
                          <span>
                            <strong>{friend.name}</strong>{" "}
                            <span style={{ color: "var(--accent-cyan)", fontFamily: "var(--font-mono)", fontSize: "0.78rem" }}>
                              @{friend.username}
                            </span>
                          </span>
                        </span>
                        <span className="group-check-box">
                          {checked && <Check size={13} />}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="profile-actions-row">
                <button type="submit" className="btn btn-primary" disabled={creatingGroup}>
                  <Users size={15} />
                  {creatingGroup ? "Creating..." : "Create Group Chat"}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setShowGroupModal(false)}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {forwardSourceMsg && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Forward message"
          onClick={() => setForwardSourceMsg(null)}
        >
          <div className="profile-modal" onClick={(e) => e.stopPropagation()}>
            <div className="profile-modal-header">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Forward size={18} color="var(--accent-cyan)" />
                <h2 style={{ margin: 0, fontSize: "1.06rem", fontWeight: 700 }}>
                  Forward Message
                </h2>
              </div>
              <button
                type="button"
                className="arrow-nav-btn"
                onClick={() => setForwardSourceMsg(null)}
                aria-label="Close forward dialog"
              >
                <X size={16} />
              </button>
            </div>

            {forwardError && <div className="profile-error">{forwardError}</div>}

            <div className="chat-forward-preview">
              {forwardSourceMsg.message_type === "voice" && forwardSourceMsg.media_url ? (
                <div className="chat-pending-voice-preview" style={{ width: "100%" }}>
                  <VoiceMessagePlayer src={forwardSourceMsg.media_url} variant="pending" />
                </div>
              ) : forwardSourceMsg.message_type === "image" && forwardSourceMsg.media_url ? (
                <img
                  src={forwardSourceMsg.media_url}
                  alt="Message attachment preview"
                  className="chat-pending-thumb"
                />
              ) : null}
              {forwardSourceMsg.content && (
                <div className="chat-forward-preview-text">{forwardSourceMsg.content}</div>
              )}
              {!forwardSourceMsg.content && forwardSourceMsg.message_type === "voice" && (
                <div className="chat-forward-preview-text">Voice message</div>
              )}
            </div>

            <form className="profile-form" onSubmit={(e) => void handleSubmitForward(e)}>
              <div className="form-field">
                <span>
                  Choose Chats or Friends ({forwardRoomIds.length + forwardFriendIds.length} selected)
                </span>
                <div className="group-members-picker">
                  {rooms.map((room) => {
                    const checked = forwardRoomIds.includes(room.id);
                    const otherMember = !room.is_group
                      ? room.members.find((m) => m.id !== activeProfile.id)
                      : null;
                    return (
                      <button
                        key={room.id}
                        type="button"
                        className={`group-member-option ${checked ? "selected" : ""}`}
                        onClick={() =>
                          setForwardRoomIds((prev) =>
                            prev.includes(room.id)
                              ? prev.filter((id) => id !== room.id)
                              : [...prev, room.id]
                          )
                        }
                      >
                        <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          {room.is_group ? (
                            <span className="chat-room-avatar" style={{ width: 30, height: 30 }}>
                              <Users size={14} />
                            </span>
                          ) : (
                            <AvatarBadge
                              name={otherMember?.name ?? room.name}
                              avatarColor={otherMember?.avatar_color}
                              avatarImage={otherMember?.avatar_image}
                              className="user-avatar-sm"
                              style={{ width: 30, height: 30, fontSize: "0.72rem" }}
                            />
                          )}
                          <span>
                            <strong>{room.name}</strong>{" "}
                            <span style={{ color: "var(--text-secondary)", fontSize: "0.76rem" }}>
                              {room.is_group ? `Group (${room.members.length})` : "Direct Chat"}
                            </span>
                          </span>
                        </span>
                        <span className="group-check-box">{checked && <Check size={13} />}</span>
                      </button>
                    );
                  })}

                  {friends
                    .filter(
                      (f) =>
                        !rooms.some(
                          (r) => !r.is_group && r.members.some((m) => m.id === f.id)
                        )
                    )
                    .map((friend) => {
                      const checked = forwardFriendIds.includes(friend.id);
                      return (
                        <button
                          key={friend.id}
                          type="button"
                          className={`group-member-option ${checked ? "selected" : ""}`}
                          onClick={() =>
                            setForwardFriendIds((prev) =>
                              prev.includes(friend.id)
                                ? prev.filter((id) => id !== friend.id)
                                : [...prev, friend.id]
                            )
                          }
                        >
                          <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                            <AvatarBadge
                              name={friend.name}
                              avatarColor={friend.avatar_color}
                              avatarImage={friend.avatar_image}
                              className="user-avatar-sm"
                              style={{ width: 30, height: 30, fontSize: "0.72rem" }}
                            />
                            <span>
                              <strong>{friend.name}</strong>{" "}
                              <span
                                style={{
                                  color: "var(--accent-cyan)",
                                  fontFamily: "var(--font-mono)",
                                  fontSize: "0.78rem",
                                }}
                              >
                                @{friend.username}
                              </span>
                            </span>
                          </span>
                          <span className="group-check-box">{checked && <Check size={13} />}</span>
                        </button>
                      );
                    })}
                </div>
              </div>

              <div className="profile-actions-row">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={forwarding || (forwardRoomIds.length === 0 && forwardFriendIds.length === 0)}
                >
                  <Forward size={15} />
                  {forwarding
                    ? "Forwarding..."
                    : `Forward (${forwardRoomIds.length + forwardFriendIds.length})`}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setForwardSourceMsg(null)}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {roomToDelete && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Confirm delete whole chat"
          onClick={() => setRoomToDelete(null)}
        >
          <div className="profile-modal" style={{ maxWidth: 440 }} onClick={(e) => e.stopPropagation()}>
            <div className="profile-modal-header">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Trash2 size={18} color="#f87171" />
                <h2 style={{ margin: 0, fontSize: "1.06rem", fontWeight: 700 }}>
                  Delete Whole Chat
                </h2>
              </div>
              <button
                type="button"
                className="arrow-nav-btn"
                onClick={() => setRoomToDelete(null)}
                aria-label="Close delete chat dialog"
              >
                <X size={16} />
              </button>
            </div>
            <p style={{ margin: "0 0 18px", color: "var(--text-secondary)", lineHeight: 1.5 }}>
              Are you sure you want to permanently delete <strong>{roomToDelete.name}</strong>? All
              messages, photos, and voice notes in this chat will be deleted for all participants.
            </p>
            <div className="profile-actions-row">
              <button
                type="button"
                className="btn btn-danger"
                disabled={deletingChat}
                onClick={() => void handleConfirmDeleteChat()}
              >
                <Trash2 size={15} />
                {deletingChat ? "Deleting..." : "Delete Whole Chat"}
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => setRoomToDelete(null)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {showClearChatConfirm && activeRoom && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Confirm clear all chat"
          onClick={() => setShowClearChatConfirm(false)}
        >
          <div className="profile-modal" style={{ maxWidth: 440 }} onClick={(e) => e.stopPropagation()}>
            <div className="profile-modal-header">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <Eraser size={18} color="#f59e0b" />
                <h2 style={{ margin: 0, fontSize: "1.06rem", fontWeight: 700 }}>
                  Clear All Chat
                </h2>
              </div>
              <button
                type="button"
                className="arrow-nav-btn"
                onClick={() => setShowClearChatConfirm(false)}
                aria-label="Close clear chat dialog"
              >
                <X size={16} />
              </button>
            </div>
            <p style={{ margin: "0 0 18px", color: "var(--text-secondary)", lineHeight: 1.5 }}>
              Clear all messages, photos, and voice notes in <strong>{activeRoom.name}</strong>? The
              conversation and members will stay intact.
            </p>
            <div className="profile-actions-row">
              <button
                type="button"
                className="btn btn-danger"
                disabled={clearingChat}
                onClick={() => void handleConfirmClearChat()}
              >
                <Eraser size={15} />
                {clearingChat ? "Clearing..." : "Clear All Chat"}
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => setShowClearChatConfirm(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {showLeaveGroupConfirm && activeRoom?.is_group && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="Confirm leave group chat"
          onClick={() => setShowLeaveGroupConfirm(false)}
        >
          <div className="profile-modal" style={{ maxWidth: 440 }} onClick={(e) => e.stopPropagation()}>
            <div className="profile-modal-header">
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <LogOut size={18} color="#f59e0b" />
                <h2 style={{ margin: 0, fontSize: "1.06rem", fontWeight: 700 }}>
                  Leave Group Chat
                </h2>
              </div>
              <button
                type="button"
                className="arrow-nav-btn"
                onClick={() => setShowLeaveGroupConfirm(false)}
                aria-label="Close leave group dialog"
              >
                <X size={16} />
              </button>
            </div>
            <p style={{ margin: "0 0 18px", color: "var(--text-secondary)", lineHeight: 1.5 }}>
              Leave <strong>{activeRoom.name}</strong>? You will no longer receive messages from
              this group.
              {activeRoom.members.length <= 1
                ? " Since you are the last remaining member, leaving will also delete the empty group."
                : activeRoom.created_by === activeProfile.id
                ? " Group Admin ownership will automatically pass to the next member."
                : ""}
            </p>
            <div className="profile-actions-row">
              <button
                type="button"
                className="btn btn-primary"
                disabled={leavingGroup}
                onClick={() => void handleConfirmLeaveGroup()}
              >
                <LogOut size={15} />
                {leavingGroup ? "Leaving..." : "Leave Group"}
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => setShowLeaveGroupConfirm(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
