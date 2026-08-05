import { Link } from "react-router-dom";
import { SAVED_LOOKS } from "../prototypeData";

export default function Saved() {
  return (
    <main className="page-surface saved-page">
      <header className="topbar">
        <div>
          <h1>Saved Looks</h1>
          <p>{SAVED_LOOKS.length} outfits saved</p>
        </div>
        <button className="btn" type="button">New Look</button>
      </header>

      <div className="content-pad saved-grid">
        {SAVED_LOOKS.map((look, index) => (
          <article className="saved-card" key={look.id} style={{ animationDelay: `${index * 60}ms` }}>
            <div className="image-tile saved-cover-large">
              <img src={look.coverImage} alt={look.name} />
              <div className="saved-cover-overlay">
                <div className="saved-cover-stack">
                  {look.items.slice(0, 3).map((item) => (
                    <div className="image-tile" key={item.id}>
                      <img src={item.image} alt={item.name} />
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="saved-meta">
              <strong>{look.name}</strong>
              <span>{look.date} · {look.items.length} items</span>
            </div>
            <div className="saved-card-actions">
              <Link
                className="btn secondary"
                to="/visualize"
                state={{ outfitItemIds: look.items.map((item) => item.id), source: look.name }}
              >
                Try On
              </Link>
            </div>
          </article>
        ))}
      </div>
    </main>
  );
}
