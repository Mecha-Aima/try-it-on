import type { ComponentType } from "react";
import { NavLink } from "react-router-dom";

interface IconProps {
  size?: number;
}

const icons = {
  Home: ({ size = 18 }: IconProps) => (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
      <path d="M9 22V12h6v10" />
    </svg>
  ),
  Hanger: ({ size = 18 }: IconProps) => (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20.38 18H3.62a1 1 0 0 1-.7-1.71L12 8" />
      <path d="M12 8V5" />
      <circle cx="12" cy="4" r="1" />
    </svg>
  ),
  Chat: ({ size = 18 }: IconProps) => (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  ),
  Heart: ({ size = 18 }: IconProps) => (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z" />
    </svg>
  ),
  Sparkles: ({ size = 18 }: IconProps) => (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 2l2.4 5.4L20 10l-5.6 2.6L12 18l-2.4-5.4L4 10l5.6-2.6z" />
      <path d="M19 17l1 2 2 1-2 1-1 2-1-2-2-1 2-1z" />
    </svg>
  ),
  Settings: ({ size = 18 }: IconProps) => (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-2.82 1.17V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 7.27 19.7l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 3.27 14H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.3 7.27l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 10 3.27V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 2.73 1.21l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 20.73 10H21a2 2 0 0 1 0 4h-.09A1.65 1.65 0 0 0 19.4 15z" />
    </svg>
  ),
} satisfies Record<string, ComponentType<IconProps>>;

const tabs = [
  { to: "/", label: "Dashboard", Icon: icons.Home },
  { to: "/wardrobe", label: "My Wardrobe", Icon: icons.Hanger },
  { to: "/chat", label: "AI Stylist", Icon: icons.Chat },
  { to: "/visualize", label: "Virtual Try-On", Icon: icons.Sparkles },
  { to: "/saved", label: "Saved Looks", Icon: icons.Heart },
  { to: "/profile", label: "Settings", Icon: icons.Settings },
] as const;

export function BottomNav() {
  return (
    <nav className="app-nav" aria-label="Primary navigation">
      <div className="app-nav-brand">
        <span>
          Wardrobe<em>AI</em>
        </span>
      </div>

      <div className="app-nav-links">
        {tabs.map(({ to, label, Icon }) => (
          <NavLink className="app-nav-link" key={to} to={to} end={to === "/"}>
            <Icon />
            <span>{label}</span>
          </NavLink>
        ))}
      </div>

      <div className="app-nav-user">
        <img src="https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=80&h=80&fit=crop&auto=format" alt="" />
        <div>
          <strong>Areej Fatima</strong>
          <span>@areejf</span>
        </div>
      </div>
    </nav>
  );
}
