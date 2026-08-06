import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { deleteSavedLook, listSavedLooks } from "../api/saved";
import { wardrobeImageUrl } from "../api/wardrobe";
import type { SavedLookOut } from "../types/api";

export default function Saved() {
  const [looks, setLooks] = useState<SavedLookOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listSavedLooks();
      setLooks(data.saved_looks);
    } catch (loadError) {
      setError(loadError instanceof Error ? loadError.message : "Couldn't load your saved looks.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const handleDelete = async (savedLookId: string) => {
    try {
      await deleteSavedLook(savedLookId);
      setLooks((current) => current.filter((look) => look.id !== savedLookId));
    } catch (deleteError) {
      setError(deleteError instanceof Error ? deleteError.message : "Couldn't delete that saved look.");
    }
  };

  return (
    <main className="page-surface saved-page">
      <header className="topbar">
        <div>
          <h1>Saved Looks</h1>
          <p>{loading ? "Loading…" : `${looks.length} outfits saved`}</p>
        </div>
        <Link className="btn" to="/chat">Create from AI Stylist</Link>
      </header>

      {error ? (
        <div className="content-pad">
          <div className="chat-error" role="alert">{error}</div>
        </div>
      ) : null}

      <div className="content-pad saved-grid">
        {!loading && looks.length === 0 ? (
          <section className="panel tryon-empty-state">
            <strong>No saved looks yet</strong>
            <span>Save an outfit from the stylist chat or the visualize screen to see it here.</span>
            <Link className="btn secondary" to="/chat">Open AI Stylist</Link>
          </section>
        ) : null}

        {looks.map((look, index) => (
          <article className="saved-card" key={look.id} style={{ animationDelay: `${index * 60}ms` }}>
            <div className="image-tile saved-cover-large">
              {look.cover_image_path ? <img src={wardrobeImageUrl(look.cover_image_path)} alt={look.name} /> : null}
              <div className="saved-cover-overlay">
                <div className="saved-cover-stack">
                  {look.items.slice(0, 3).map((item) => (
                    <div className="image-tile" key={item.id}>
                      <img src={wardrobeImageUrl(item.image_path)} alt={item.name ?? item.category ?? "Wardrobe item"} />
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="saved-meta">
              <strong>{look.name}</strong>
              <span>{new Date(look.created_at).toLocaleDateString()} · {look.items.length} items</span>
            </div>
            <div className="saved-card-actions">
              <Link
                className="btn secondary"
                to="/visualize"
                state={{ outfitItemIds: look.items.map((item) => item.id), source: look.name }}
              >
                Try On
              </Link>
              <button className="btn ghost wardrobe-delete-button" type="button" onClick={() => void handleDelete(look.id)}>
                Delete
              </button>
            </div>
          </article>
        ))}
      </div>
    </main>
  );
}
