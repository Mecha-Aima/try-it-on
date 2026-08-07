import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  anchorMatch,
  createChatThread,
  deleteChatThread,
  getChatThread,
  listChatThreads,
  sendChatMessage,
  uploadChatAttachment,
} from "../api/chat";
import { createSavedLook } from "../api/saved";
import { listWardrobeItems, wardrobeImageUrl } from "../api/wardrobe";
import type { ChatThreadOut, OutfitItem, WardrobeItemOut } from "../types/api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  timestamp: string;
  attachmentImagePath?: string | null;
  outfit?: {
    title: string;
    items: OutfitItem[];
  } | null;
}

export default function Chat() {
  const [searchParams, setSearchParams] = useSearchParams();
  const threadIdFromUrl = searchParams.get("thread_id");

  const [threads, setThreads] = useState<ChatThreadOut[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(threadIdFromUrl);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [savingLookId, setSavingLookId] = useState<string | null>(null);
  const [savedLookMessageId, setSavedLookMessageId] = useState<string | null>(null);

  // Attachment state (wardrobe item anchor vs external file upload)
  const [anchorItem, setAnchorItem] = useState<WardrobeItemOut | null>(null);
  const [attachedImageFile, setAttachedImageFile] = useState<File | null>(null);
  const [attachedImagePath, setAttachedImagePath] = useState<string | null>(null);
  const [attachmentUploading, setAttachmentUploading] = useState(false);

  const [attachMenuOpen, setAttachMenuOpen] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerItems, setPickerItems] = useState<WardrobeItemOut[]>([]);
  const [pickerLoading, setPickerLoading] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  // Load list of chat threads on mount
  useEffect(() => {
    let active = true;
    listChatThreads()
      .then((res) => {
        if (active) setThreads(res.threads);
      })
      .catch(() => {
        if (active) setThreads([]);
      });
    return () => {
      active = false;
    };
  }, []);

  // Sync active thread with URL param or load details when thread changes
  useEffect(() => {
    if (threadIdFromUrl && threadIdFromUrl !== activeThreadId) {
      setActiveThreadId(threadIdFromUrl);
    }
  }, [threadIdFromUrl, activeThreadId]);

  useEffect(() => {
    if (!activeThreadId) {
      setMessages([]);
      return;
    }
    let active = true;
    setLoadingHistory(true);
    getChatThread(activeThreadId)
      .then((res) => {
        if (!active) return;
        setMessages(
          res.messages.map((m) => ({
            id: m.id,
            role: m.role,
            text: m.content,
            attachmentImagePath: m.attachment_image_path,
            timestamp: new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
            outfit: m.outfit,
          }))
        );
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Couldn't load chat history.");
      })
      .finally(() => {
        if (active) setLoadingHistory(false);
      });
    return () => {
      active = false;
    };
  }, [activeThreadId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const handleStartNewThread = async () => {
    setError(null);
    try {
      const newThread = await createChatThread();
      setThreads((prev) => [newThread, ...prev]);
      setActiveThreadId(newThread.id);
      setSearchParams({ thread_id: newThread.id });
      setMessages([]);
      setAnchorItem(null);
      setAttachedImageFile(null);
      setAttachedImagePath(null);
    } catch {
      setActiveThreadId(null);
      setSearchParams({});
      setMessages([]);
    }
  };

  const handleSelectThread = (id: string) => {
    setActiveThreadId(id);
    setSearchParams({ thread_id: id });
    setAnchorItem(null);
    setAttachedImageFile(null);
    setAttachedImagePath(null);
  };

  const handleDeleteThread = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await deleteChatThread(id);
      setThreads((prev) => prev.filter((t) => t.id !== id));
      if (activeThreadId === id) {
        setActiveThreadId(null);
        setSearchParams({});
        setMessages([]);
      }
    } catch {
      setError("Couldn't delete chat thread.");
    }
  };

  const openPicker = async () => {
    setAttachMenuOpen(false);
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

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setAttachMenuOpen(false);
    setAnchorItem(null);
    setAttachedImageFile(file);
    setAttachmentUploading(true);
    setError(null);

    try {
      const res = await uploadChatAttachment(file);
      setAttachedImagePath(res.attachment_image_path);
    } catch (uploadErr) {
      setError(uploadErr instanceof Error ? uploadErr.message : "Couldn't upload attachment image.");
      setAttachedImageFile(null);
      setAttachedImagePath(null);
    } finally {
      setAttachmentUploading(false);
      if (e.target) e.target.value = "";
    }
  };

  const clearAttachments = () => {
    setAnchorItem(null);
    setAttachedImageFile(null);
    setAttachedImagePath(null);
  };

  const handleSend = async () => {
    let text = input.trim();
    const currentAnchor = anchorItem;
    const currentAttachmentPath = attachedImagePath;

    if (!text) {
      if (currentAnchor) {
        text = "What goes well with this wardrobe item?";
      } else if (currentAttachmentPath || attachedImageFile) {
        text = "What goes well with this uploaded item?";
      } else {
        return;
      }
    }
    if (sending || attachmentUploading) return;

    setMessages((current) => [
      ...current,
      {
        id: `u${Date.now()}`,
        role: "user",
        text: currentAnchor ? `${text} (anchored to: ${currentAnchor.name ?? currentAnchor.category ?? "item"})` : text,
        attachmentImagePath: currentAttachmentPath,
        timestamp: "Just now",
      },
    ]);
    setInput("");
    clearAttachments();
    setSending(true);
    setError(null);

    try {
      if (currentAnchor) {
        const res = await anchorMatch(currentAnchor.id, text);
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
        const res = await sendChatMessage({
          message: text,
          thread_id: activeThreadId,
          attachment_image_path: currentAttachmentPath,
        });

        if (!activeThreadId) {
          setActiveThreadId(res.thread_id);
          setSearchParams({ thread_id: res.thread_id });
        }

        // Refresh thread list sidebar
        listChatThreads().then((r) => setThreads(r.threads)).catch(() => {});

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
        <div className="chat-sidebar-head" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2>AI Stylist</h2>
          <button
            className="btn secondary"
            type="button"
            style={{ fontSize: "0.8rem", padding: "0.4rem 0.75rem" }}
            onClick={handleStartNewThread}
          >
            + New Chat
          </button>
        </div>

        <div className="chat-sidebar-actions" style={{ overflowY: "auto", flex: 1, marginTop: "1rem" }}>
          <p className="section-kicker">Recent Chats</p>
          {threads.length === 0 ? (
            <p className="chat-sidebar-hint">No past chats yet. Start a new session to talk to your stylist.</p>
          ) : (
            <div className="chat-threads-list" style={{ display: "flex", flexDirection: "column", gap: "0.4rem" }}>
              {threads.map((t) => (
                <div
                  key={t.id}
                  onClick={() => handleSelectThread(t.id)}
                  style={{
                    padding: "0.6rem 0.75rem",
                    borderRadius: "8px",
                    cursor: "pointer",
                    background: activeThreadId === t.id ? "var(--surface-2, #f0ece8)" : "transparent",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    transition: "background 0.15s ease",
                  }}
                >
                  <div style={{ overflow: "hidden" }}>
                    <span style={{ fontSize: "0.85rem", fontWeight: activeThreadId === t.id ? 600 : 400, display: "block", textOverflow: "ellipsis", whiteSpace: "nowrap", overflow: "hidden" }}>
                      {t.title}
                    </span>
                  </div>
                  <button
                    type="button"
                    style={{ background: "none", border: "none", cursor: "pointer", opacity: 0.5, padding: "2px 4px" }}
                    onClick={(e) => handleDeleteThread(t.id, e)}
                    title="Delete thread"
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </aside>

      <section className="chat-main">
        <header className="chat-header">
          <div>
            <h1>Styling chat</h1>
            <p>Ask styling questions, chat about fashion, or discover outfits from your closet</p>
          </div>
        </header>

        <div className="messages">
          {loadingHistory ? (
            <div className="chat-welcome">
              <p>Loading your chat history…</p>
            </div>
          ) : messages.length === 0 ? (
            <div className="chat-welcome">
              <strong>How can I help style you today?</strong>
              <p>Ask any fashion question, or tap the clip below to attach wardrobe items or upload a photo!</p>
            </div>
          ) : null}

          {messages.map((message) => (
            <div className="message-row" data-role={message.role} key={message.id}>
              <div className="message-stack">
                {message.attachmentImagePath ? (
                  <div style={{ marginBottom: "0.5rem", maxWidth: "160px", borderRadius: "8px", overflow: "hidden" }}>
                    <img
                      src={wardrobeImageUrl(message.attachmentImagePath)}
                      alt="Attachment"
                      style={{ width: "100%", height: "auto", display: "block" }}
                    />
                  </div>
                ) : null}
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
          {/* Attachment Preview Chips */}
          {anchorItem ? (
            <div className="anchor-chip">
              <img src={wardrobeImageUrl(anchorItem.image_path)} alt={anchorItem.name ?? "anchor item"} />
              <span>Wardrobe Item: {anchorItem.name ?? anchorItem.category ?? "Selected item"}</span>
              <button type="button" onClick={clearAttachments} aria-label="Remove item">
                ×
              </button>
            </div>
          ) : null}

          {attachedImagePath || attachedImageFile ? (
            <div className="anchor-chip">
              {attachedImagePath ? (
                <img src={wardrobeImageUrl(attachedImagePath)} alt="Uploaded item" />
              ) : null}
              <span>{attachmentUploading ? "Uploading photo…" : attachedImageFile?.name ?? "Uploaded image"}</span>
              <button type="button" onClick={clearAttachments} aria-label="Remove upload">
                ×
              </button>
            </div>
          ) : null}

          {/* Hidden native file input */}
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            style={{ display: "none" }}
            onChange={handleFileSelect}
          />

          {/* Attachment options popover */}
          {attachMenuOpen ? (
            <>
              <div
                style={{
                  position: "fixed",
                  inset: 0,
                  zIndex: 99,
                }}
                onClick={() => setAttachMenuOpen(false)}
              />
              <div
                className="soft-panel"
                style={{
                  position: "absolute",
                  bottom: "70px",
                  left: "1rem",
                  zIndex: 100,
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.25rem",
                  padding: "0.5rem",
                  boxShadow: "0 4px 12px rgba(0,0,0,0.15)",
                  background: "var(--surface-1, #ffffff)",
                  borderRadius: "10px",
                }}
              >
                <button
                  type="button"
                  className="btn secondary"
                  style={{ textAlign: "left", fontSize: "0.85rem", padding: "0.4rem 0.75rem" }}
                  onClick={openPicker}
                >
                  👕 Pick from Wardrobe
                </button>
                <button
                  type="button"
                  className="btn secondary"
                  style={{ textAlign: "left", fontSize: "0.85rem", padding: "0.4rem 0.75rem" }}
                  onClick={() => {
                    setAttachMenuOpen(false);
                    fileInputRef.current?.click();
                  }}
                >
                  📷 Upload New Photo
                </button>
              </div>
            </>
          ) : null}

          {/* Wardrobe item picker modal */}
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
                        setAttachedImageFile(null);
                        setAttachedImagePath(null);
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
              className="chat-attach-btn"
              onClick={() => setAttachMenuOpen((prev) => !prev)}
              aria-label="Attach wardrobe item or upload photo"
              title="Attach item or photo"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21.44 11.05 12.35 20.14a6 6 0 0 1-8.49-8.49l9.09-9.09a4 4 0 0 1 5.66 5.66l-9.09 9.09a2 2 0 0 1-2.83-2.83l8.49-8.48" />
              </svg>
            </button>
            <input
              type="text"
              placeholder={
                anchorItem
                  ? "What should go with this wardrobe item?"
                  : attachedImagePath
                  ? "What goes well with this uploaded item?"
                  : "Type a message or ask for styling advice..."
              }
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") handleSend();
              }}
            />
            <button
              type="button"
              disabled={(!input.trim() && !anchorItem && !attachedImagePath && !attachedImageFile) || sending || attachmentUploading}
              onClick={handleSend}
              aria-label="Send message"
            >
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
