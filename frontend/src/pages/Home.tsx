import { Link } from "react-router-dom";
import { CHAT_HISTORY, WARDROBE } from "../prototypeData";

export default function Home() {
  return (
    <main className="page-surface">
      <header className="topbar">
        <div>
          <h1>Good morning, Areej ✦</h1>
          <p>Here's your style for today</p>
        </div>
        <button className="icon-button" type="button" aria-label="Notifications">
          <span className="notification-dot" />
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
            <path d="M13.73 21a2 2 0 0 1-3.46 0" />
          </svg>
        </button>
      </header>

      <div className="content-pad two-col dashboard-grid">
        <div className="dashboard-main">
          <section>
            <p className="section-kicker">Today's Recommendation</p>
            <div className="panel recommendation-card">
              <div className="recommendation-head">
                <div>
                  <h2>Business Casual</h2>
                  <span>94% match · 4 items</span>
                </div>
                <div className="score-ring">94%</div>
              </div>

              <div className="outfit-thumb-grid">
                {[WARDROBE[0], WARDROBE[3], WARDROBE[5], WARDROBE[8]].map((item) => (
                  <article className="dashboard-outfit-item" key={item.id}>
                    <div className="image-tile outfit-thumb">
                      <img src={item.image} alt={item.name} />
                    </div>
                    <span>{item.name}</span>
                  </article>
                ))}
              </div>

              <div className="recommendation-actions">
                <Link className="btn" to="/saved">View Full Outfit</Link>
                <Link className="btn secondary" to="/visualize">Visualize</Link>
              </div>
            </div>
          </section>

          <section>
            <div className="section-title-row">
              <p className="section-kicker">Recent Uploads</p>
              <Link to="/wardrobe">View all</Link>
            </div>
            <div className="recent-grid">
              {WARDROBE.slice(0, 6).map((item, index) => (
                <div className="image-tile recent-item" key={item.id} style={{ animationDelay: `${index * 50}ms` }}>
                  <img src={item.image} alt={item.name} />
                </div>
              ))}
            </div>
          </section>
        </div>

        <aside className="dashboard-side">
          <div className="stat-grid">
            {[
              { value: "32", label: "in wardrobe" },
              { value: "6", label: "saved looks" },
            ].map((item) => (
              <div className="panel stat-card" key={item.label}>
                <strong>{item.value}</strong>
                <span>{item.label}</span>
              </div>
            ))}
          </div>

          <section className="panel dashboard-chat-rail">
            <div className="section-title-row">
              <p className="section-kicker">Continue Chatting</p>
              <Link to="/chat">New chat</Link>
            </div>
            <div className="chat-history-list">
              {CHAT_HISTORY.map((chat) => (
                <Link className="soft-panel chat-history-card" key={chat.id} to="/chat">
                  <span>{chat.title}</span>
                  <small>{chat.time}</small>
                </Link>
              ))}
            </div>
          </section>
        </aside>
      </div>
    </main>
  );
}
