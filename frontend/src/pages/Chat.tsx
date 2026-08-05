import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { CHAT_HISTORY, WARDROBE } from "../prototypeData";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  timestamp: string;
  summary?: boolean;
  outfitCard?: {
    title: string;
    match: number;
    itemIds: string[];
  };
}

const initialMessages: ChatMessage[] = [
  {
    id: "m1",
    role: "user",
    text: "What should I wear to my presentation today?",
    timestamp: "5 min ago",
  },
  {
    id: "m2",
    role: "assistant",
    text: "For your presentation, I recommend a clean and professional look that makes you feel confident.",
    timestamp: "5 min ago",
    outfitCard: { title: "Smart Business Casual", match: 94, itemIds: ["w1", "w4", "w6", "w9"] },
  },
  {
    id: "m3",
    role: "user",
    text: "Can you suggest something more casual?",
    timestamp: "Just now",
  },
  {
    id: "m4",
    role: "assistant",
    text: "This combination is professional, comfortable, and perfect for making a great impression.",
    timestamp: "Just now",
    summary: true,
  },
];

const chatPresets: Record<string, { title: string; time: string; messages: ChatMessage[] }> = {
  c1: {
    title: "Office outfit ideas",
    time: "5 min ago",
    messages: initialMessages,
  },
  c2: {
    title: "Summer party outfit",
    time: "Yesterday",
    messages: [
      {
        id: "c2m1",
        role: "user",
        text: "I need a summer party look that feels relaxed but still polished.",
        timestamp: "Yesterday",
      },
      {
        id: "c2m2",
        role: "assistant",
        text: "Try a breezy combination with light layers and clean footwear from your wardrobe.",
        timestamp: "Yesterday",
        outfitCard: { title: "Summer Party", match: 91, itemIds: ["w15", "w14", "w17"] },
      },
    ],
  },
  c3: {
    title: "University casual look",
    time: "2 days ago",
    messages: [
      {
        id: "c3m1",
        role: "user",
        text: "Give me a comfortable university outfit.",
        timestamp: "2 days ago",
      },
      {
        id: "c3m2",
        role: "assistant",
        text: "A simple tee, jeans, and sneakers will keep things easy and put together.",
        timestamp: "2 days ago",
        outfitCard: { title: "Campus Casual", match: 89, itemIds: ["w21", "w13", "w17"] },
      },
    ],
  },
  c4: {
    title: "Party night out",
    time: "3 days ago",
    messages: [
      {
        id: "c4m1",
        role: "user",
        text: "I want something sharper for a night out.",
        timestamp: "3 days ago",
      },
      {
        id: "c4m2",
        role: "assistant",
        text: "A darker palette with structured pieces will give you a stronger evening look.",
        timestamp: "3 days ago",
        outfitCard: { title: "Night Out", match: 90, itemIds: ["w3", "w19", "w16"] },
      },
    ],
  },
  c5: {
    title: "Travel outfit",
    time: "1 week ago",
    messages: [
      {
        id: "c5m1",
        role: "user",
        text: "Can you suggest a travel outfit that still looks neat?",
        timestamp: "1 week ago",
      },
      {
        id: "c5m2",
        role: "assistant",
        text: "Go for a soft top, comfortable bottoms, and easy sneakers for movement.",
        timestamp: "1 week ago",
        outfitCard: { title: "Travel Day", match: 87, itemIds: ["w15", "w13", "w17"] },
      },
    ],
  },
};

export default function Chat() {
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [input, setInput] = useState("");
  const [typing, setTyping] = useState(false);
  const [activeChat, setActiveChat] = useState("c1");
  const [isNewChat, setIsNewChat] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, typing]);

  useEffect(() => {
    if (activeChat in chatPresets) {
      setMessages(chatPresets[activeChat].messages);
      setIsNewChat(false);
    }
  }, [activeChat]);

  const startNewChat = () => {
    setActiveChat("new");
    setMessages([]);
    setInput("");
    setTyping(false);
    setIsNewChat(true);
  };

  const handleSend = () => {
    if (!input.trim()) return;
    const userText = input;

    setMessages((current) => [
      ...current,
      { id: `m${Date.now()}`, role: "user", text: userText, timestamp: "Just now" },
    ]);
    setInput("");
    setTyping(true);
    setIsNewChat(false);

    window.setTimeout(() => {
      setTyping(false);
      setMessages((current) => [
        ...current,
        {
          id: `mr${Date.now()}`,
          role: "assistant",
          text: current.length <= 1
            ? "For that occasion, here's a great match pulled from your wardrobe."
            : "Here's a great match from your wardrobe for that occasion:",
          timestamp: "Just now",
          outfitCard: { title: "Weekend Casual", match: 88, itemIds: ["w7", "w2", "w5"] },
        },
      ]);
    }, 900);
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
          <button className="chat-new-button" type="button" onClick={startNewChat}>+ New Chat</button>
          <p className="section-kicker">Chat History</p>
        </div>
        <div className="chat-thread-list">
          {CHAT_HISTORY.map((chat) => (
            <button
              className="chat-thread-button"
              data-active={activeChat === chat.id}
              key={chat.id}
              type="button"
              onClick={() => setActiveChat(chat.id)}
            >
              <span>{chat.title}</span>
              <small>{chat.time}</small>
            </button>
          ))}
        </div>
      </aside>

      <section className="chat-main">
        <header className="chat-header">
          <div>
            <h1>{isNewChat ? "New chat" : (chatPresets[activeChat]?.title ?? "Office outfit ideas")}</h1>
            <p>{isNewChat ? "Start a fresh styling conversation" : (chatPresets[activeChat]?.time ?? "5 min ago")}</p>
          </div>
        </header>

        <div className="messages">
          {isNewChat && messages.length === 0 ? (
            <div className="chat-welcome">
              <strong>How can I help style you today?</strong>
              <p>Ask for outfit ideas, dress codes, color matching, or a look for a specific occasion.</p>
            </div>
          ) : null}

          {messages.map((message) => {
            const outfitItems = message.outfitCard
              ? message.outfitCard.itemIds.map((id) => WARDROBE.find((item) => item.id === id)).filter(Boolean)
              : [];

            return (
              <div className="message-row" data-role={message.role} key={message.id}>
                <div className="message-stack" data-summary={message.summary ? "true" : "false"}>
                  <div className="message-bubble">{message.text}</div>
                  {message.outfitCard ? (
                    <div className="outfit-message-card">
                      <div className="outfit-message-grid">
                        {outfitItems.map((item) => item ? (
                          <div className="outfit-message-item" key={item.id}>
                            <div className="image-tile">
                              <img src={item.image} alt={item.name} />
                            </div>
                            <span>{item.name}</span>
                          </div>
                        ) : null)}
                      </div>
                      <Link className="btn secondary outfit-visualize-button" to="/visualize">
                        Visualize Outfit
                      </Link>
                    </div>
                  ) : null}
                </div>
              </div>
            );
          })}

          {typing ? (
            <div className="typing-indicator">
              {[0, 1, 2].map((index) => <span key={index} style={{ animationDelay: `${index * 200}ms` }} />)}
            </div>
          ) : null}
          <div ref={bottomRef} />
        </div>

        <footer className="chat-input-wrap">
          <div className="chat-input">
            <input
              type="text"
              placeholder="Type a message..."
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") handleSend();
              }}
            />
            <button type="button" disabled={!input.trim()} onClick={handleSend} aria-label="Send message">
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
