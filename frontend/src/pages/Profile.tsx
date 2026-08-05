import { useEffect, useRef, useState } from "react";
import { authClient } from "../auth";

interface UserProfile {
  id: string;
  email: string;
  name?: string | null;
}

const styles = ["Minimalist", "Streetwear", "Business", "Formal", "Casual", "Boho", "Sporty"];
const occasions = ["Work", "University", "Party", "Wedding", "Travel", "Casual"];
const defaultColors = ["#111111", "#434343", "#274a84", "#3d7f38", "#a27d17", "#823a36", "#bcbcbc", "#f8f8f8"];
const settingsSections = ["Profile", "Style Preferences", "Account", "Notifications", "Privacy"];

export default function Profile() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [selectedStyle, setSelectedStyle] = useState("Minimalist");
  const [selectedOccasions, setSelectedOccasions] = useState(["Work", "Casual"]);
  const [activeSection, setActiveSection] = useState("Profile");
  const [favoriteColors, setFavoriteColors] = useState(defaultColors);
  const [activeFavoriteColor, setActiveFavoriteColor] = useState(defaultColors[0]);
  const [manageColor, setManageColor] = useState<string | null>(null);
  const colorPickerRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    authClient.getSession().then((res) => {
      if (res.data?.user) setUser(res.data.user);
    });
  }, []);

  const handleSignOut = async () => {
    await authClient.signOut();
    window.location.href = "/";
  };

  const toggleOccasion = (occasion: string) => {
    setSelectedOccasions((current) =>
      current.includes(occasion) ? current.filter((item) => item !== occasion) : [...current, occasion],
    );
  };

  const addFavoriteColor = (color: string) => {
    const normalizedColor = color.toUpperCase();
    setFavoriteColors((current) => (current.includes(normalizedColor) ? current : [...current, normalizedColor]));
    setActiveFavoriteColor(normalizedColor);
    setManageColor(normalizedColor);
  };

  const removeFavoriteColor = (colorToRemove: string) => {
    setFavoriteColors((current) => {
      const nextColors = current.filter((color) => color !== colorToRemove);
      if (activeFavoriteColor === colorToRemove) {
        setActiveFavoriteColor(nextColors[0] ?? "");
      }
      return nextColors;
    });
    setManageColor((current) => (current === colorToRemove ? null : current));
  };

  return (
    <main className="page-surface">
      <header className="topbar">
        <div>
          <h1>Settings</h1>
          <p>Manage your account and style preferences</p>
        </div>
      </header>

      <div className="settings-layout">
        <aside className="settings-sidebar">
          <div className="settings-profile">
            <img src="https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=100&h=100&fit=crop&auto=format" alt="" />
            <div>
              <strong>{user?.name || "Areej Fatima"}</strong>
              <span>{user?.email || "areej@mail.com"}</span>
            </div>
          </div>
          {settingsSections.map((section) => (
            <button
              data-active={activeSection === section}
              key={section}
              type="button"
              onClick={() => setActiveSection(section)}
            >
              {section}
            </button>
          ))}

          <button className="settings-signout" type="button" onClick={handleSignOut}>
            Sign out
          </button>
        </aside>

        <section className="settings-content">
          {activeSection === "Profile" ? (
            <div className="settings-profile-layout">
              <div className="settings-profile-stack">
                <section className="panel settings-profile-card-large">
                  <div className="settings-card-head">
                    <h2>Profile</h2>
                  </div>
                  <div className="settings-card-body settings-card-body-profile">
                    <div className="settings-preview-tile">
                      <img src="https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=260&h=260&fit=crop&auto=format" alt="Avatar preview" />
                    </div>
                    <div className="settings-profile-copy">
                      <strong>{user?.name || "Username"}</strong>
                      <p>Display name shown across your wardrobe</p>
                      <button className="btn secondary" type="button">Change Avatar</button>
                      <span>JPG, PNG · Max 5MB</span>
                    </div>
                  </div>
                </section>

                <section className="panel settings-profile-card-large">
                  <div className="settings-card-head">
                    <h2>Body Photo <span>— used in Virtual Try-On</span></h2>
                  </div>
                  <div className="settings-card-body settings-card-body-profile">
                    <div className="settings-preview-tile">
                      <img src="https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=260&h=260&fit=crop&auto=format" alt="Body photo preview" />
                    </div>
                    <div className="settings-profile-copy">
                      <strong>Current body photo</strong>
                      <p>This photo is used for front & side view visualization.</p>
                      <button className="btn secondary" type="button">Change Body Photo</button>
                      <span>JPG, PNG · Max 10MB · Full-body preferred</span>
                    </div>
                  </div>
                </section>
              </div>

              <aside className="panel settings-profile-placeholder" aria-hidden="true" />
            </div>
          ) : null}

          {activeSection === "Style Preferences" ? (
            <div className="settings-style-layout">
              <section className="panel settings-pref-panel">
                <div className="settings-card-head">
                  <h2>Style Preferences</h2>
                </div>
                <div className="settings-card-body">
                  <p className="settings-helper-copy">Preferred Style — select all that apply</p>
                  <div className="choice-row settings-style-row">
                    {styles.map((style) => (
                      <button data-active={selectedStyle === style} key={style} type="button" onClick={() => setSelectedStyle(style)}>
                        {style}
                      </button>
                    ))}
                  </div>
                </div>
              </section>

              <section className="panel settings-pref-panel">
                <div className="settings-card-head">
                  <h2>Favorite Colors</h2>
                </div>
                <div className="settings-card-body">
                  <div className="color-row settings-color-row">
                    {favoriteColors.map((color, index) => (
                      <div className="settings-color-chip" key={color}>
                        <button
                          aria-label={`Favorite color ${index + 1}`}
                          data-active={activeFavoriteColor === color}
                          data-manage={manageColor === color}
                          style={{ background: color }}
                          type="button"
                          onClick={() => {
                            setActiveFavoriteColor(color);
                            setManageColor((current) => (current === color ? null : color));
                          }}
                        />
                        <button
                          aria-label={`Delete color ${color}`}
                          className="settings-color-delete"
                          data-visible={manageColor === color}
                          type="button"
                          onClick={() => removeFavoriteColor(color)}
                        >
                          Delete
                        </button>
                      </div>
                    ))}
                    <button className="add-color" type="button" onClick={() => colorPickerRef.current?.click()}>+</button>
                    <input
                      ref={colorPickerRef}
                      aria-label="Add favorite color"
                      className="settings-color-picker-input"
                      type="color"
                      onChange={(event) => addFavoriteColor(event.target.value)}
                    />
                  </div>
                </div>
              </section>

              <section className="panel settings-pref-panel">
                <div className="settings-card-head">
                  <h2>Occasions</h2>
                </div>
                <div className="settings-card-body">
                  <div className="choice-row settings-style-row">
                    {occasions.map((occasion) => (
                      <button
                        data-active={selectedOccasions.includes(occasion)}
                        key={occasion}
                        type="button"
                        onClick={() => toggleOccasion(occasion)}
                      >
                        {occasion}
                      </button>
                    ))}
                  </div>
                </div>
              </section>

              <aside className="panel settings-profile-placeholder" aria-hidden="true" />
            </div>
          ) : null}
        </section>
      </div>
    </main>
  );
}
