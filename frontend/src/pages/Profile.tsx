import { useEffect, useMemo, useRef, useState } from "react";
import { listAvatars } from "../api/avatar";
import { getUserPreferences, updateUserPreferences } from "../api/preferences";
import { wardrobeImageUrl } from "../api/wardrobe";
import { authClient } from "../auth";
import type { AvatarOut } from "../types/api";

interface UserProfile {
  id: string;
  email: string;
  name?: string | null;
}

const styles = ["Minimalist", "Streetwear", "Business", "Formal", "Casual", "Boho", "Sporty"];
const occasions = ["Work", "University", "Party", "Wedding", "Travel", "Casual"];
const defaultColors = ["#111111", "#434343", "#274A84", "#3D7F38", "#A27D17", "#823A36", "#BCBCBC", "#F8F8F8"];
const settingsSections = ["Profile", "Style Preferences", "Account", "Notifications", "Privacy"];

export default function Profile() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [activeSection, setActiveSection] = useState("Profile");
  const [avatars, setAvatars] = useState<AvatarOut[]>([]);
  const [avatarsLoading, setAvatarsLoading] = useState(true);
  const [avatarError, setAvatarError] = useState<string | null>(null);

  const [selectedStyles, setSelectedStyles] = useState<string[]>(["Minimalist"]);
  const [selectedOccasions, setSelectedOccasions] = useState<string[]>(["Work", "Casual"]);
  const [favoriteColors, setFavoriteColors] = useState(defaultColors);
  const [activeFavoriteColor, setActiveFavoriteColor] = useState(defaultColors[0]);
  const [manageColor, setManageColor] = useState<string | null>(null);
  const [preferencesLoading, setPreferencesLoading] = useState(true);
  const [preferencesSaving, setPreferencesSaving] = useState(false);
  const [preferencesError, setPreferencesError] = useState<string | null>(null);
  const [preferencesSaved, setPreferencesSaved] = useState(false);
  const colorPickerRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    authClient.getSession().then((res) => {
      if (res.data?.user) {
        setUser(res.data.user);
      } else {
        setUser({
          id: "5ffb1c52-7bd5-4bf9-9ba5-2f3556a0e2c3",
          email: "aimo.malik77@gmail.com",
          name: "Aimen Ameer Malik",
        });
      }
    });
  }, []);

  useEffect(() => {
    let active = true;

    const loadAvatars = async () => {
      setAvatarsLoading(true);
      setAvatarError(null);
      try {
        const data = await listAvatars();
        if (!active) return;
        setAvatars(data.avatars);
      } catch (error) {
        if (!active) return;
        setAvatarError(error instanceof Error ? error.message : "Couldn't load your avatars.");
      } finally {
        if (active) setAvatarsLoading(false);
      }
    };

    const loadPreferences = async () => {
      setPreferencesLoading(true);
      setPreferencesError(null);
      try {
        const data = await getUserPreferences();
        if (!active) return;
        setSelectedStyles(data.style_archetypes.length > 0 ? data.style_archetypes : ["Minimalist"]);
        setFavoriteColors(data.favorite_colors.length > 0 ? data.favorite_colors : defaultColors);
        setSelectedOccasions(data.preferred_occasions.length > 0 ? data.preferred_occasions : ["Work", "Casual"]);
        setActiveFavoriteColor((current) => data.favorite_colors[0] ?? current ?? defaultColors[0]);
      } catch (error) {
        if (!active) return;
        setPreferencesError(error instanceof Error ? error.message : "Couldn't load your preferences.");
      } finally {
        if (active) setPreferencesLoading(false);
      }
    };

    void loadAvatars();
    void loadPreferences();

    return () => {
      active = false;
    };
  }, []);

  const defaultAvatar = useMemo(
    () => avatars.find((avatar) => avatar.is_default) ?? avatars[0] ?? null,
    [avatars],
  );

  const handleSignOut = async () => {
    await authClient.signOut();
    window.location.href = "/auth";
  };

  const toggleStyle = (style: string) => {
    setPreferencesSaved(false);
    setSelectedStyles((current) =>
      current.includes(style) ? current.filter((item) => item !== style) : [...current, style],
    );
  };

  const toggleOccasion = (occasion: string) => {
    setPreferencesSaved(false);
    setSelectedOccasions((current) =>
      current.includes(occasion) ? current.filter((item) => item !== occasion) : [...current, occasion],
    );
  };

  const addFavoriteColor = (color: string) => {
    const normalizedColor = color.toUpperCase();
    setPreferencesSaved(false);
    setFavoriteColors((current) => (current.includes(normalizedColor) ? current : [...current, normalizedColor]));
    setActiveFavoriteColor(normalizedColor);
    setManageColor(normalizedColor);
  };

  const removeFavoriteColor = (colorToRemove: string) => {
    setPreferencesSaved(false);
    setFavoriteColors((current) => {
      const nextColors = current.filter((color) => color !== colorToRemove);
      if (activeFavoriteColor === colorToRemove) {
        setActiveFavoriteColor(nextColors[0] ?? "");
      }
      return nextColors;
    });
    setManageColor((current) => (current === colorToRemove ? null : current));
  };

  const handleSavePreferences = async () => {
    setPreferencesSaving(true);
    setPreferencesError(null);
    setPreferencesSaved(false);
    try {
      const data = await updateUserPreferences({
        style_archetypes: selectedStyles,
        favorite_colors: favoriteColors,
        preferred_occasions: selectedOccasions,
      });
      setSelectedStyles(data.style_archetypes);
      setFavoriteColors(data.favorite_colors);
      setSelectedOccasions(data.preferred_occasions);
      setActiveFavoriteColor(data.favorite_colors[0] ?? "");
      setPreferencesSaved(true);
    } catch (error) {
      setPreferencesError(error instanceof Error ? error.message : "Couldn't save your preferences.");
    } finally {
      setPreferencesSaving(false);
    }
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
            {defaultAvatar ? <img src={wardrobeImageUrl(defaultAvatar.image_path)} alt="" /> : null}
            <div>
              <strong>{user?.name || "Username"}</strong>
              <span>{user?.email || "you@example.com"}</span>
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
                      {defaultAvatar ? <img src={wardrobeImageUrl(defaultAvatar.image_path)} alt="Avatar preview" /> : null}
                    </div>
                    <div className="settings-profile-copy">
                      <strong>{user?.name || "Username"}</strong>
                      <p>Display name shown across your wardrobe</p>
                      <button className="btn secondary" type="button">Manage Avatar in Visualize</button>
                      <span>{avatarsLoading ? "Loading avatars…" : avatarError ?? "JPG, PNG · Saved in your avatar library"}</span>
                    </div>
                  </div>
                </section>

                <section className="panel settings-profile-card-large">
                  <div className="settings-card-head">
                    <h2>Body Photo <span>— used in Virtual Try-On</span></h2>
                  </div>
                  <div className="settings-card-body settings-card-body-profile">
                    <div className="settings-preview-tile">
                      {defaultAvatar ? <img src={wardrobeImageUrl(defaultAvatar.image_path)} alt="Body photo preview" /> : null}
                    </div>
                    <div className="settings-profile-copy">
                      <strong>{defaultAvatar?.label || "Current body photo"}</strong>
                      <p>This saved avatar is used for try-on generation until you choose another one.</p>
                      <button className="btn secondary" type="button">Change in Visualize</button>
                      <span>{avatarsLoading ? "Loading avatars…" : avatarError ?? "Saved avatar library powers virtual try-on"}</span>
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
                      <button data-active={selectedStyles.includes(style)} key={style} type="button" onClick={() => toggleStyle(style)}>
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
                            setPreferencesSaved(false);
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

              <section className="panel settings-pref-panel">
                <div className="settings-card-body settings-preferences-actions">
                  {preferencesError ? <div className="chat-error" role="alert">{preferencesError}</div> : null}
                  {preferencesSaved ? <div className="tryon-success-copy">Preferences saved</div> : null}
                  <button className="btn" disabled={preferencesLoading || preferencesSaving} type="button" onClick={() => void handleSavePreferences()}>
                    {preferencesSaving ? "Saving…" : "Save Preferences"}
                  </button>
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
