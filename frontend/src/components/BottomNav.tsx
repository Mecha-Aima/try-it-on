import { NavLink } from "react-router-dom";

const tabs = [
  { to: "/", label: "Home", icon: "🏠" },
  { to: "/wardrobe", label: "Wardrobe", icon: "👗" },
  { to: "/chat", label: "Chat", icon: "💬" },
  { to: "/visualize", label: "Visualize", icon: "✨" },
  { to: "/profile", label: "Profile", icon: "👤" },
] as const;

export function BottomNav() {
  return (
    <nav
      style={{
        position: "fixed",
        bottom: 0,
        left: 0,
        right: 0,
        display: "flex",
        borderTop: "1px solid #e5e7eb",
        background: "#fff",
        zIndex: 50,
      }}
    >
      {tabs.map(({ to, label, icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === "/"}
          style={({ isActive }) => ({
            flex: 1,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            padding: "8px 0 12px",
            fontSize: 10,
            fontWeight: isActive ? 600 : 400,
            color: isActive ? "#6366f1" : "#6b7280",
            textDecoration: "none",
            gap: 2,
          })}
        >
          <span style={{ fontSize: 22 }}>{icon}</span>
          {label}
        </NavLink>
      ))}
    </nav>
  );
}
