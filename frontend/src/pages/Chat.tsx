import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { anchorMatch, sendChatMessage } from "../api/chat";
import { createSavedLook } from "../api/saved";
import { listWardrobeItems, wardrobeImageUrl } from "../api/wardrobe";
import type { OutfitItem, WardrobeItemOut } from "../types/api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  timestamp: string;
  outfit?: {
    title: string;
    items: OutfitItem[];
  } | null;
}

export default function Chat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savingLookId, setSavingLookId] = useState<string | null>(null);
  const [savedLookMessageId, setSavedLookMessageId] = useState<string | null>(null);

  // Anchor (item-anchored matching) state
  const [anchorItem, setAnchorItem] = useState<WardrobeItemOut | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerItems, setPickerItems] = useState<WardrobeItemOut[]>([]);
  const [pickerLoading, setPickerLoading] = useState(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const openPicker = async () => {
    setPickerOpen(true);
    if (pickerItems.length > 0) return;
    setPickerLoading(true);
    try {
      const data = await listWardrobeItems({ limit: 100 });
      setPickerItems(data.items.filter((item) => item.status === "ready"));
    } catch {
      setError("Couldn't load your wardrobe items. Please try again.");
    } finally {
      setPickerLoading(false);
    }
  };

  const handleSend = async () => {
    const text = input.trim();
    if (!text || sending) return;

    const currentAnchor = anchorItem;
    setMessages((current) => [
      ...current,
      {
        id: `u${Date.now()}`,
        role: "user",
        text: currentAnchor ? `${text} (anchored to: ${currentAnchor.name ?? currentAnchor.category ?? "item"})` : text,
        timestamp: "Just now",
      },
    ]);
    setInput("");
    setSending(true);
    setError(null);

    try {
      if (currentAnchor) {
        // Item-anchored matching: constrained retrieval to complementary categories
        const res = await anchorMatch(currentAnchor.id, text);
        setAnchorItem(null);
        setMessages((current) => [
          ...current,
          {
            id: `a${Date.now()}`,
            role: "assistant",
            text:
              res.matches.length > 0
                ? `Here are pieces from your wardrobe that pair well with your ${res.anchor_item.name ?? res.anchor_item.category ?? "item"}.`
                : "I couldn't find complementary items in your wardrobe for that piece yet.",
            timestamp: "Just now",
            outfit:
              res.matches.length > 0
                ? {
                    title: `Matches for your ${res.anchor_item.name ?? res.anchor_item.category ?? "item"}`,
                    items: [
                      {
                        item_id: res.anchor_item.id,
                        image_path: res.anchor_item.image_path,
                        category: res.anchor_item.category ?? "top",
                      },
                      ...res.matches.slice(0, 3).map((m) => ({
                        item_id: m.id,
                        image_path: m.image_path,
                        category: m.category ?? "accessory",
                      })),
                    ],
                  }
                : null,
          },
        ]);
      } else {
        // Full-outfit occasion-based recommendation
        const res = await sendChatMessage(text);
        setMessages((current) => [
          ...current,
          {
            id: res.message_id,
            role: "assistant",
            text: res.text ?? (res.outfit ? `Here's a look from your wardrobe: ${res.outfit.title}` : ""),
            timestamp: "Just now",
            outfit: res.outfit,
          },
        ]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSending(false);
    }
  };

  const handleSaveLook = async (message: ChatMessage) => {
    if (!message.outfit) return;
    const suggestedName = window.prompt("Name this saved look", message.outfit.title);
    if (!suggestedName || !suggestedName.trim()) return;

    setSavingLookId(message.id);
    setError(null);
    try {
      await createSavedLook({
        name: suggestedName.trim(),
        outfit_item_ids: message.outfit.items.map((item) => item.item_id),
      });
      setSavedLookMessageId(message.id);
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : "Couldn't save this look.");
    } finally {
      setSavingLookId(null);
    }
  };

  return (
    <main className="page-surface chat-page">
      <aside className="chat-sidebar">
        <div className="chat-sidebar-head">
          <div>
            <h2>AI Stylist</h2>
          </div>
        </div>
        <div className="chat-sidebar-actions">
          <p className="section-kicker">How it works</p>
          <p className="chat-sidebar-hint">
            Ask for an outfit for any occasion, or attach one of your items to find pieces that go with it.
          </p>
        </div>
      </aside>

      <section className="chat-main">
        <header className="chat-header">
          <div>
            <h1>Styling chat</h1>
            <p>Recommendations come from your own wardrobe</p>
          </div>
        </header>

        <div className="messages">
          {messages.length === 0 ? (
            <div className="chat-welcome">
              <strong>How can I help style you today?</strong>
              <p>Ask for outfit ideas for an occasion, or tap the pin below to match one of your items.</p>
            </div>
          ) : null}

          {messages.map((message) => (
            <div className="message-row" data-role={message.role} key={message.id}>
              <div className="message-stack">
                {message.text ? <div className="message-bubble">{message.text}</div> : null}
                {message.outfit ? (
                  <div className="outfit-message-card">
                    <div className="outfit-message-grid">
                      {message.outfit.items.map((item) => (
                        <div className="outfit-message-item" key={item.item_id}>
                          <div className="image-tile">
                            <img src={wardrobeImageUrl(item.image_path)} alt={item.category} />
                          </div>
                          <span>{item.category}</span>
                        </div>
                      ))}
                    </div>
                    <Link
                      className="btn secondary outfit-visualize-button"
                      to="/visualize"
                      state={{ outfitItemIds: message.outfit.items.map((i) => i.item_id) }}
                    >
                      Visualize Outfit
                    </Link>
                    <button
                      className="btn"
                      disabled={savingLookId === message.id}
                      type="button"
                      onClick={() => void handleSaveLook(message)}
                    >
                      {savedLookMessageId === message.id ? "Saved Look ✓" : savingLookId === message.id ? "Saving…" : "Save Look"}
                    </button>
                  </div>
                ) : null}
              </div>
            </div>
          ))}

          {sending ? (
            <div className="typing-indicator" aria-label="Stylist is thinking">
              {[0, 1, 2].map((index) => (
                <span key={index} style={{ animationDelay: `${index * 200}ms` }} />
              ))}
            </div>
          ) : null}

          {error ? (
            <div className="chat-error" role="alert">
              {error}
            </div>
          ) : null}
          <div ref={bottomRef} />
        </div>

        <footer className="chat-input-wrap">
          {anchorItem ? (
            <div className="anchor-chip">
              <img src={wardrobeImageUrl(anchorItem.image_path)} alt={anchorItem.name ?? "anchor item"} />
              <span>{anchorItem.name ?? anchorItem.category ?? "Selected item"}</span>
              <button type="button" onClick={() => setAnchorItem(null)} aria-label="Remove anchor item">
                ×
              </button>
            </div>
          ) : null}

          {pickerOpen ? (
            <div className="anchor-picker">
              <div className="anchor-picker-head">
                <strong>Pick an item to match</strong>
                <button type="button" onClick={() => setPickerOpen(false)} aria-label="Close item picker">
                  ×
                </button>
              </div>
              {pickerLoading ? (
                <p className="anchor-picker-empty">Loading your wardrobe…</p>
              ) : pickerItems.length === 0 ? (
                <p className="anchor-picker-empty">No ready wardrobe items yet — upload some first.</p>
              ) : (
                <div className="anchor-picker-grid">
                  {pickerItems.map((item) => (
                    <button
                      type="button"
                      key={item.id}
                      className="anchor-picker-item"
                      onClick={() => {
                        setAnchorItem(item);
                        setPickerOpen(false);
                      }}
                    >
                      <img src={wardrobeImageUrl(item.image_path)} alt={item.name ?? item.category ?? "wardrobe item"} />
                      <span>{item.name ?? item.category ?? "item"}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : null}

          <div className="chat-input">
            <button
              type="button"
              onClick={openPicker}
              aria-label="Attach a wardrobe item to match"
              title="Match one of my items"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21.44 11.05 12.35 20.14a6 6 0 0 1-8.49-8.49l9.09-9.09a4 4 0 0 1 5.66 5.66l-9.09 9.09a2 2 0 0 1-2.83-2.83l8.49-8.48" />
              </svg>
            </button>
            <input
              type="text"
              placeholder={anchorItem ? "What should go with this item?" : "Type a message..."}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") handleSend();
              }}
            />
            <button type="button" disabled={!input.trim() || sending} onClick={handleSend} aria-label="Send message">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="m22 2-7 20-4-9-9-4 20-7Z" />
                <path d="M22 2 11 13" />
              </svg>
            </button>
          </div>
        </footer>
      </section>
    </main>
  );
}
