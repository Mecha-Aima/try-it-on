import { useEffect, useState } from "react";
import { authClient } from "../auth";

interface UserProfile {
  id: string;
  email: string;
  name?: string | null;
}

export default function Profile() {
  const [user, setUser] = useState<UserProfile | null>(null);

  useEffect(() => {
    authClient.getSession().then((res) => {
      if (res.data?.user) {
        setUser(res.data.user);
      }
    });
  }, []);

  const handleSignOut = async () => {
    await authClient.signOut();
    window.location.href = "/auth";
  };

  return (
    <main style={{ padding: "24px 16px 80px" }}>
      <h1>Profile</h1>
      {user && (
        <div style={{ marginTop: 16 }}>
          <p><strong>Email:</strong> {user.email}</p>
          <p><strong>Name:</strong> {user.name ?? "—"}</p>
          <button
            onClick={handleSignOut}
            style={{
              marginTop: 24,
              padding: "10px 20px",
              background: "#ef4444",
              color: "#fff",
              border: "none",
              borderRadius: 8,
              cursor: "pointer",
            }}
          >
            Sign out
          </button>
        </div>
      )}
      <p style={{ color: "#6b7280", marginTop: 16 }}>Account settings — coming in a later phase.</p>
    </main>
  );
}
