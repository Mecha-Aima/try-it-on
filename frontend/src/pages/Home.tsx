import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { authClient } from "../auth";
import { listChatThreads } from "../api/chat";
import { listSavedLooks } from "../api/saved";
import { listWardrobeItems, wardrobeImageUrl } from "../api/wardrobe";
import type { ChatThreadOut, SavedLookOut, WardrobeItemOut } from "../types/api";

// Greeting based on local time
function greeting(): string {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

function formatRelativeTime(isoString: string): string {
  const diff = Date.now() - new Date(isoString).getTime();
  const mins = Math.floor(diff / 60_000);
  if (mins < 2) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return new Date(isoString).toLocaleDateString();
}

function Skeleton({ w = "100%", h = "1rem", radius = "6px" }: { w?: string; h?: string; radius?: string }) {
  return (
    <span style={{ display: "block", width: w, height: h, borderRadius: radius, background: "var(--surface-2,#f0ece8)", animation: "pulse 1.4s ease-in-out infinite" }} />
  );
}

export default function Home() {
  const [userName, setUserName] = useState<string | null>(null);
  const [wardrobeItems, setWardrobeItems] = useState<WardrobeItemOut[]>([]);
  const [wardrobeTotal, setWardrobeTotal] = useState<number | null>(null);
  const [wardrobeLoading, setWardrobeLoading] = useState(true);
  const [savedLooks, setSavedLooks] = useState<SavedLookOut[]>([]);
  const [savedTotal, setSavedTotal] = useState<number | null>(null);
  const [savedLoading, setSavedLoading] = useState(true);
  const [chatThreads, setChatThreads] = useState<ChatThreadOut[]>([]);
  const [chatThreadsLoading, setChatThreadsLoading] = useState(true);

  useEffect(() => {
    authClient.getSession().then((res: unknown) => {
      const user = (res as { data?: { user?: { name?: string | null; email?: string } } }).data?.user;
      if (user?.name) setUserName(user.name.split(" ")[0]);
      else if (user?.email) setUserName(user.email.split("@")[0]);
      else setUserName("Aimen");
    });
  }, []);

  useEffect(() => {
    let active = true;
    setWardrobeLoading(true);
    listWardrobeItems({ limit: 6, offset: 0 })
      .then((d) => { if (active) { setWardrobeItems(d.items); setWardrobeTotal(d.total); } })
      .catch(() => { if (active) setWardrobeTotal(0); })
      .finally(() => { if (active) setWardrobeLoading(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setSavedLoading(true);
    listSavedLooks()
      .then((d) => { if (active) { setSavedLooks(d.saved_looks); setSavedTotal(d.saved_looks.length); } })
      .catch(() => { if (active) setSavedTotal(0); })
      .finally(() => { if (active) setSavedLoading(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    setChatThreadsLoading(true);
    listChatThreads()
      .then((d) => { if (active) setChatThreads(d.threads); })
      .catch(() => { if (active) setChatThreads([]); })
      .finally(() => { if (active) setChatThreadsLoading(false); });
    return () => { active = false; };
  }, []);

  const latestLook = savedLooks[0] ?? null;
  const readyItems = wardrobeItems.filter((i) => i.status === "ready");

  return (
    <main className="page-surface">
      <style>{`@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}.empty-box{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.75rem;padding:2rem 1.5rem;text-align:center;color:var(--text-muted,#9c8e82)}.empty-box svg{opacity:.35}.empty-box p{margin:0;font-size:.875rem;line-height:1.5}`}</style>

      <header className="topbar">
        <div>
          <h1>{greeting()}, {userName ? userName : <Skeleton w="80px" h="1.2rem" />} ✦</h1>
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

          {/* TODAY'S RECOMMENDATION */}
          <section>
            <p className="section-kicker">Today's Recommendation</p>
            <div className="panel recommendation-card">
              {savedLoading ? (
                <>
                  <div className="recommendation-head">
                    <div style={{ display: "flex", flexDirection: "column", gap: ".4rem" }}>
                      <Skeleton w="160px" h="1.4rem" /><Skeleton w="100px" h=".85rem" />
                    </div>
                    <Skeleton w="52px" h="52px" radius="50%" />
                  </div>
                  <div className="outfit-thumb-grid">
                    {[0,1,2,3].map((i) => (
                      <div className="dashboard-outfit-item" key={i}>
                        <Skeleton w="100%" h="120px" radius="10px" /><Skeleton w="60%" h=".75rem" />
                      </div>
                    ))}
                  </div>
                </>
              ) : latestLook ? (
                <>
                  <div className="recommendation-head">
                    <div>
                      <h2>{latestLook.name}</h2>
                      <span>{latestLook.items.length} item{latestLook.items.length !== 1 ? "s" : ""}</span>
                    </div>
                    <div className="score-ring" aria-hidden="true">
                      <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor">
                        <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
                      </svg>
                    </div>
                  </div>
                  <div className="outfit-thumb-grid">
                    {latestLook.items.slice(0, 4).map((item) => (
                      <article className="dashboard-outfit-item" key={item.id}>
                        <div className="image-tile outfit-thumb">
                          <img src={wardrobeImageUrl(item.image_path)} alt={item.name ?? item.category ?? "Item"} loading="lazy" />
                        </div>
                        <span>{item.name ?? item.category ?? "Item"}</span>
                      </article>
                    ))}
                  </div>
                  <div className="recommendation-actions">
                    <Link className="btn" to="/saved">View Full Outfit</Link>
                    <Link className="btn secondary" to="/visualize">Visualize</Link>
                  </div>
                </>
              ) : (
                <div className="empty-box">
                  <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4">
                    <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>
                  </svg>
                  <p>No saved looks yet.<br/>Chat with the AI Stylist to get your first outfit recommendation.</p>
                  <Link className="btn" to="/chat">Start styling →</Link>
                </div>
              )}
            </div>
          </section>

          {/* RECENT UPLOADS */}
          <section>
            <div className="section-title-row">
              <p className="section-kicker">Recent Uploads</p>
              <Link to="/wardrobe">View all</Link>
            </div>
            {wardrobeLoading ? (
              <div className="recent-grid">
                {[0,1,2,3,4,5].map((i) => (
                  <div className="image-tile recent-item" key={i}><Skeleton w="100%" h="100%" radius="10px" /></div>
                ))}
              </div>
            ) : readyItems.length > 0 ? (
              <div className="recent-grid">
                {readyItems.slice(0, 6).map((item, idx) => (
                  <Link
                    className="image-tile recent-item"
                    key={item.id}
                    to="/wardrobe"
                    style={{ animationDelay: `${idx * 50}ms`, display: "block", overflow: "hidden" }}
                    title={item.name ?? item.category ?? "Wardrobe item"}
                  >
                    <img src={wardrobeImageUrl(item.image_path)} alt={item.name ?? item.category ?? "Item"} loading="lazy" style={{ width: "100%", height: "100%", objectFit: "cover" }} />
                  </Link>
                ))}
              </div>
            ) : wardrobeItems.length > 0 ? (
              <div className="panel empty-box" style={{ minHeight: "160px" }}>
                <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>
                <p>Your items are being processed.<br/>They'll appear here once ready.</p>
              </div>
            ) : (
              <div className="panel empty-box" style={{ minHeight: "160px" }}>
                <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/></svg>
                <p>Your wardrobe is empty.<br/>Upload your first clothing photo to get started.</p>
                <Link className="btn" to="/wardrobe">Upload now →</Link>
              </div>
            )}
          </section>
        </div>

        {/* ── Side column ── */}
        <aside className="dashboard-side">
          <div className="stat-grid">
            <div className="panel stat-card">
              {wardrobeLoading ? <Skeleton w="40px" h="2rem" /> : <strong>{wardrobeTotal ?? 0}</strong>}
              <span>in wardrobe</span>
            </div>
            <div className="panel stat-card">
              {savedLoading ? <Skeleton w="30px" h="2rem" /> : <strong>{savedTotal ?? 0}</strong>}
              <span>saved looks</span>
            </div>
          </div>

          <section className="panel dashboard-chat-rail">
            <div className="section-title-row">
              <p className="section-kicker">Continue Chatting</p>
              <Link to="/chat">New chat</Link>
            </div>
            {chatThreadsLoading ? (
              <div style={{ display: "flex", flexDirection: "column", gap: ".5rem", padding: ".5rem 0" }}>
                {[0,1,2].map((i) => <Skeleton key={i} h="2.5rem" radius="8px" />)}
              </div>
            ) : chatThreads.length > 0 ? (
              <div className="chat-history-list">
                {chatThreads.slice(0, 5).map((thread) => (
                  <Link className="soft-panel chat-history-card" key={thread.id} to={`/chat?thread_id=${thread.id}`}>
                    <span style={{ fontWeight: 600 }}>{thread.title}</span>
                    {thread.snippet ? <small style={{ display: "block", color: "var(--text-muted)", fontSize: "0.75rem", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{thread.snippet}</small> : null}
                    <small style={{ fontSize: "0.7rem", opacity: 0.8 }}>{formatRelativeTime(thread.updated_at)}</small>
                  </Link>
                ))}
              </div>
            ) : (
              <div className="empty-box" style={{ paddingBlock: "1.5rem" }}>
                <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
                <p>No chats yet. Ask your AI stylist for outfit ideas.</p>
                <Link className="btn secondary" to="/chat">Chat now</Link>
              </div>
            )}
          </section>
        </aside>
      </div>
    </main>
  );
}
