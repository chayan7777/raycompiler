import type { CSSProperties } from "react";

interface AvatarBadgeProps {
  name: string;
  avatarColor?: string;
  avatarImage?: string | null;
  className?: string;
  style?: CSSProperties;
}

export function getAvatarInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function AvatarBadge({
  name,
  avatarColor = "#22d3ee",
  avatarImage,
  className = "user-avatar-sm",
  style,
}: AvatarBadgeProps) {
  const hasPhoto = Boolean(avatarImage && avatarImage.trim());
  return (
    <span
      className={`${className} ${hasPhoto ? "has-avatar-photo" : ""}`.trim()}
      style={{
        background: `${avatarColor}22`,
        borderColor: avatarColor,
        color: avatarColor,
        ...style,
      }}
    >
      {hasPhoto ? (
        <img
          src={avatarImage!}
          alt={`${name || "User"} avatar`}
          className="avatar-badge-img"
        />
      ) : (
        getAvatarInitials(name)
      )}
    </span>
  );
}
