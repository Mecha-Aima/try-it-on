import { authClient } from "../auth";
import { WARDROBE } from "../prototypeData";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

export default function Auth() {
  const navigate = useNavigate();
  const heroCards = [WARDROBE[0], WARDROBE[5]];
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  const handleEmailSignIn = async () => {
    setError(null);
    try {
      const res = await authClient.signIn.email({
        email,
        password,
      });
      if (res?.error) {
        const signUpRes = await authClient.signUp.email({
          email,
          password,
          name: email.split("@")[0],
        });
        if (signUpRes?.error) {
          setError(signUpRes.error.message || res.error.message || "Authentication failed");
          return;
        }
      }
      navigate("/");
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    }
  };

  const handleSocialSignIn = async (provider: "google" | "apple" | "microsoft") => {
    await authClient.signIn.social({
      provider,
      callbackURL: "/",
    });
  };

  return (
    <main className="auth-page">
      <header className="auth-nav">
        <span>Wardrobe<em>AI</em></span>
        <nav>
          {["Features", "How it works", "Pricing", "About"].map((item) => (
            <a href="/" key={item}>{item}</a>
          ))}
        </nav>
        <button type="button" onClick={() => document.getElementById("auth-signin-card")?.scrollIntoView({ behavior: "smooth", block: "center" })}>Login</button>
      </header>

      <section className="auth-hero">
        <div className="auth-copy">
          <p className="section-kicker">AI-Powered Styling</p>
          <h1>
            Your wardrobe,
            <br />
            styled with <em>clarity.</em>
          </h1>
          <p>
            Upload your closet once, chat through what you need, and get polished outfit suggestions
            from pieces you already own—then preview the look before you head out.
          </p>
          <div className="button-row auth-hero-actions">
            <button className="btn" type="button" onClick={() => document.getElementById("auth-signin-card")?.scrollIntoView({ behavior: "smooth", block: "center" })}>Get started free</button>
            <a className="auth-inline-link" href="/">See how it works</a>
          </div>
          <div className="auth-signin-card" id="auth-signin-card">
            <p className="section-kicker">Sign in</p>
            <div className="auth-provider-grid">
              <button className="auth-provider-button" type="button" onClick={() => handleSocialSignIn("google")}>Google</button>
              <button className="auth-provider-button" type="button" onClick={() => handleSocialSignIn("apple")}>Apple</button>
              <button className="auth-provider-button" type="button" onClick={() => handleSocialSignIn("microsoft")}>Microsoft</button>
              <button className="auth-provider-button auth-provider-button-active" type="button">Email</button>
            </div>
            <div className="auth-email-form">
              <input
                type="email"
                placeholder="Email address"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
              <input
                type="password"
                placeholder="Password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
              <button className="btn" type="button" disabled={!email || !password} onClick={handleEmailSignIn}>
                Continue with Email
              </button>
              {error && <p style={{ color: "#ef4444", marginTop: "8px", fontSize: "14px" }}>{error}</p>}
            </div>
          </div>
        </div>

        <div className="auth-visual">
          <div className="auth-hero-stage">
            <div className="phone-mock image-tile">
              <img src="https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=480&h=840&fit=crop&auto=format" alt="Styled outfit preview" />
              <div>
                <strong>Business Casual Edit</strong>
                <span>AI-picked from your own wardrobe</span>
              </div>
            </div>
          </div>
          <div className="auth-outfit-stack">
            {heroCards.map((item, index) => (
              <div className={`floating-item floating-item-${index + 1}`} key={item.id}>
                <div className="image-tile">
                  <img src={item.image} alt={item.name} />
                </div>
                <small>Outfit {String.fromCharCode(65 + index)}</small>
                <span>{item.name}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="auth-features">
        {[
          ["Auto-tagged wardrobe", "Upload photos once. Our AI automatically categorizes every item."],
          ["Conversational styling", "Chat naturally and get outfit combinations from your closet."],
          ["Virtual try-on", "See realistic visualizations before you commit."],
        ].map(([title, body]) => (
          <article key={title}>
            <span>✦</span>
            <h2>{title}</h2>
            <p>{body}</p>
          </article>
        ))}
      </section>
    </main>
  );
}
