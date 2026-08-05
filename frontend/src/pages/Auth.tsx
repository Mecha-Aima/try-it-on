import { authClient } from "../auth";

/**
 * Auth page — allows users to sign in or sign up via Neon Auth.
 */
export default function Auth() {
  const handleSignIn = async () => {
    await authClient.signIn.email({
      email: "user@example.com",
      password: "password",
    });
  };

  return (
    <main
      style={{
        minHeight: "100dvh",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: 24,
        gap: 16,
      }}
    >
      <h1 style={{ marginBottom: 8 }}>Try-it-on</h1>
      <p style={{ color: "#6b7280", textAlign: "center" }}>
        Your AI personal stylist
      </p>
      <button
        onClick={handleSignIn}
        style={{
          padding: "12px 32px",
          background: "#6366f1",
          color: "#fff",
          border: "none",
          borderRadius: 10,
          fontSize: 16,
          cursor: "pointer",
          marginTop: 16,
        }}
      >
        Sign in / Sign up
      </button>
    </main>
  );
}
