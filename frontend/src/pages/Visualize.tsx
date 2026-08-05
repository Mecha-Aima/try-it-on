import { useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { type PrototypeWardrobeItem, WARDROBE } from "../prototypeData";
import "./Wardrobe.css";

const avatarChoices = [
  "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=900&h=1400&fit=crop&auto=format",
  "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=900&h=1400&fit=crop&auto=format",
];

const frontImages = [
  "https://images.unsplash.com/photo-1550246140-5119ae4790b8?w=900&h=1200&fit=crop&auto=format",
  "https://images.unsplash.com/photo-1529139574466-a303027c1d8b?w=900&h=1200&fit=crop&auto=format",
];

const sideImages = [
  "https://images.unsplash.com/photo-1483985988355-763728e1935b?w=900&h=1200&fit=crop&auto=format",
  "https://images.unsplash.com/photo-1509631179647-0177331693ae?w=900&h=1200&fit=crop&auto=format",
];

const defaultOutfitIds = ["w1", "w4", "w6"];
const backgroundOptions = ["Minimalist", "Studio", "Nature", "Beach", "Mall", "Streets"] as const;

interface EditDraft {
  id: string;
  name: string;
  category: PrototypeWardrobeItem["category"];
  color: string;
  material: string;
  season: string;
  occasion: string;
  tags: string;
}

function createDraft(item: PrototypeWardrobeItem): EditDraft {
  return {
    id: item.id,
    name: item.name,
    category: item.category,
    color: item.color,
    material: item.material,
    season: item.season,
    occasion: item.occasion,
    tags: item.tags.join(", "),
  };
}

export default function Visualize() {
  const location = useLocation();
  const navigate = useNavigate();
  const preselectedIds = (location.state as { outfitItemIds?: string[]; source?: string } | null)?.outfitItemIds;
  const sourceLabel = (location.state as { outfitItemIds?: string[]; source?: string } | null)?.source;
  const [selectedAvatar] = useState(0);
  const [visualizeItems, setVisualizeItems] = useState<PrototypeWardrobeItem[]>(WARDROBE.map((item) => ({ ...item, tags: [...item.tags] })));
  const [selectedBackground, setSelectedBackground] = useState<(typeof backgroundOptions)[number]>("Studio");
  const [selectedOutfitIds, setSelectedOutfitIds] = useState<string[]>(
    preselectedIds && preselectedIds.length > 0 ? preselectedIds : defaultOutfitIds,
  );
  const [pickerOpen, setPickerOpen] = useState(false);
  const [backgroundOpen, setBackgroundOpen] = useState(false);
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<EditDraft | null>(null);
  const [generated, setGenerated] = useState(false);
  const [saved, setSaved] = useState(false);
  const [shared, setShared] = useState(false);

  const outfitItems = useMemo(
    () => selectedOutfitIds
      .map((id) => visualizeItems.find((item) => item.id === id))
      .filter((item): item is (typeof WARDROBE)[number] => Boolean(item)),
    [selectedOutfitIds, visualizeItems],
  );
  const selectedItem = useMemo(
    () => visualizeItems.find((item) => item.id === selectedItemId) ?? null,
    [selectedItemId, visualizeItems],
  );

  const frontResult = useMemo(
    () => frontImages[(selectedAvatar + (selectedBackground === "Beach" || selectedBackground === "Nature" ? 1 : 0)) % frontImages.length],
    [selectedAvatar, selectedBackground],
  );
  const sideResult = useMemo(
    () => sideImages[(selectedAvatar + (selectedBackground === "Beach" || selectedBackground === "Nature" ? 1 : 0)) % sideImages.length],
    [selectedAvatar, selectedBackground],
  );

  const handleAddItem = (itemId: string) => {
    setSelectedOutfitIds((current) => [...current, itemId]);
  };

  const handleSelectItem = (item: PrototypeWardrobeItem) => {
    setSelectedItemId(item.id);
    setEditingId(null);
    setDraft(null);
  };

  const handleEditItem = (item: PrototypeWardrobeItem) => {
    setSelectedItemId(item.id);
    setEditingId(item.id);
    setDraft(createDraft(item));
  };

  const handleDeleteItem = (item: PrototypeWardrobeItem) => {
    setVisualizeItems((current) => current.filter((entry) => entry.id !== item.id));
    setSelectedOutfitIds((current) => current.filter((id) => id !== item.id));
    if (selectedItemId === item.id) {
      setSelectedItemId(null);
      setEditingId(null);
      setDraft(null);
    }
  };

  const handleSaveItem = () => {
    if (!draft) return;

    setVisualizeItems((current) =>
      current.map((item) =>
        item.id === draft.id
          ? {
              ...item,
              name: draft.name.trim(),
              category: draft.category,
              color: draft.color.trim(),
              material: draft.material.trim(),
              season: draft.season.trim(),
              occasion: draft.occasion.trim(),
              tags: draft.tags.split(",").map((tag) => tag.trim()).filter(Boolean),
            }
          : item,
      ),
    );
    setEditingId(null);
    setDraft(null);
  };

  return (
    <main className="page-surface">
      <header className="topbar">
        <div>
          <h1>Virtual Try-On</h1>
          <p>Preview your selected outfit from multiple angles</p>
        </div>
      </header>

      <div className="content-pad tryon-shell">
        <section className="panel tryon-profile-card">
          <div className="tryon-profile-copy">
            <div className="tryon-profile-thumb image-tile">
              <img src={avatarChoices[selectedAvatar]} alt="Saved body profile" />
            </div>
            <div>
              <strong>Your body profile is saved</strong>
              <span>Used for virtual try-on visualization</span>
            </div>
          </div>
          <button className="btn secondary" type="button" onClick={() => navigate("/profile")}>
            Change Photo → Settings
          </button>
        </section>

        <div className="tryon-step-row">
          <button className="tryon-step" data-active="true" type="button">1. Select Outfit</button>
          <div className="tryon-background-wrap">
            <button className="tryon-step" data-active={backgroundOpen ? "true" : "false"} type="button" onClick={() => setBackgroundOpen((current) => !current)}>
              2. Background
            </button>
            {backgroundOpen ? (
              <div className="tryon-background-control">
                <select
                  value={selectedBackground}
                  onChange={(event) => {
                    setSelectedBackground(event.target.value as (typeof backgroundOptions)[number]);
                    setBackgroundOpen(false);
                  }}
                >
                  {backgroundOptions.map((option) => (
                    <option key={option} value={option}>{option}</option>
                  ))}
                </select>
              </div>
            ) : null}
          </div>
          <button className="tryon-step" data-active={generated ? "true" : "false"} type="button" onClick={() => setGenerated(true)}>
            3. Generate
          </button>
        </div>

        <div className="tryon-layout-grid">
          <aside className="tryon-outfit-column">
            <div className="section-title-row">
              <p className="section-kicker">Select Outfit</p>
            </div>

            {sourceLabel ? <p className="tryon-source-label">From saved look: {sourceLabel}</p> : null}

            <div className="tryon-outfit-list">
              {outfitItems.map((item) => (
                <button className="tryon-outfit-card tryon-outfit-card-button" key={item.id} type="button" onClick={() => handleSelectItem(item)}>
                  <div className="image-tile">
                    <img src={item.image} alt={item.name} />
                  </div>
                  <div>
                    <small>{item.category}</small>
                    <strong>{item.name}</strong>
                  </div>
                </button>
              ))}
            </div>

            <button className="btn secondary tryon-wide-button" type="button" onClick={() => setPickerOpen(true)}>
              Choose Different Items
            </button>
          </aside>

          <section className="tryon-results-grid">
            <div>
              <div className="section-title-row">
                <p className="section-kicker">Front View</p>
              </div>
              <div className="tryon-preview-panel image-tile">
                {generated ? <img src={frontResult} alt="Try-on front result" /> : null}
                <div>Try-On Result — Front</div>
              </div>
            </div>

            <div>
              <div className="section-title-row">
                <p className="section-kicker">Side View</p>
              </div>
              <div className="tryon-preview-panel image-tile">
                {generated ? <img src={sideResult} alt="Try-on side result" /> : null}
                <div>Try-On Result — Side</div>
              </div>
            </div>
          </section>
        </div>

        <div className="tryon-bottom-bar">
          <div className="tryon-bottom-actions">
            <button className="btn" type="button" onClick={() => { setSaved(true); setShared(false); }}>
              {saved ? "Saved Outfit ✓" : "Save Outfit"}
            </button>
            <button className="btn secondary" type="button" onClick={() => { setShared(true); setSaved(false); }}>
              {shared ? "Shared ✓" : "Share"}
            </button>
          </div>
        </div>
      </div>

      {pickerOpen ? (
        <div className="tryon-picker-overlay" role="dialog" aria-modal="true">
          <div className="tryon-picker-modal">
            <div className="section-title-row">
              <p className="section-kicker">Choose Different Items</p>
              <button className="btn secondary" type="button" onClick={() => setPickerOpen(false)}>
                Close
              </button>
            </div>

            <div className="tryon-picker-list">
              {visualizeItems.map((item) => {
                const alreadyAdded = selectedOutfitIds.includes(item.id);

                return (
                  <article className="tryon-picker-item" key={item.id}>
                    <div className="image-tile">
                      <img src={item.image} alt={item.name} />
                    </div>
                    <div className="tryon-picker-copy">
                      <strong>{item.name}</strong>
                      <span>{item.category} · {item.color}</span>
                    </div>
                    {!alreadyAdded ? (
                      <button className="btn" type="button" onClick={() => handleAddItem(item.id)}>
                        Add
                      </button>
                    ) : null}
                  </article>
                );
              })}
            </div>
          </div>
        </div>
      ) : null}

      {selectedItem ? (
        <div className="tryon-item-overlay" role="dialog" aria-modal="true">
          <div className="tryon-item-modal">
            <div className="section-title-row">
              <div>
                <p className="section-kicker">Outfit Item</p>
                <h2 className="tryon-item-title">{selectedItem.name}</h2>
              </div>
              <div className="tryon-item-actions">
                <button className="btn secondary" type="button" onClick={() => handleEditItem(selectedItem)}>
                  Edit
                </button>
                <button className="btn ghost wardrobe-delete-button" type="button" onClick={() => handleDeleteItem(selectedItem)}>
                  Delete
                </button>
                <button className="btn" type="button" onClick={() => { setSelectedItemId(null); setEditingId(null); setDraft(null); }}>
                  Close
                </button>
              </div>
            </div>

            <div className="tryon-item-grid">
              <div className="wardrobe-detail-image">
                <img src={selectedItem.image} alt={selectedItem.name} />
              </div>

              <div>
                <div className="wardrobe-card-tags wardrobe-detail-tags">
                  {selectedItem.tags.map((tag) => (
                    <span key={tag}>{tag}</span>
                  ))}
                </div>

                <div className="wardrobe-detail-panel">
                  {[
                    ["Category", selectedItem.category],
                    ["Color", selectedItem.color],
                    ["Material", selectedItem.material],
                    ["Season", selectedItem.season],
                    ["Occasion", selectedItem.occasion],
                    ["Added on", selectedItem.addedOn],
                  ].map(([label, value]) => (
                    <div className="wardrobe-detail-row" key={label}>
                      <span>{label}</span>
                      <strong>{value}</strong>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {editingId && draft ? (
        <div className="wardrobe-edit-overlay" role="dialog" aria-modal="true">
          <div className="wardrobe-edit-modal">
            <div className="wardrobe-section-header">
              <div>
                <p className="wardrobe-eyebrow">Edit item</p>
                <h2>{draft.name}</h2>
              </div>
              <button className="wardrobe-ghost-button" type="button" onClick={() => { setEditingId(null); setDraft(null); }}>
                Cancel
              </button>
            </div>

            <div className="wardrobe-edit-grid">
              <label>
                <span>Name</span>
                <input value={draft.name} onChange={(event) => setDraft((current) => current ? { ...current, name: event.target.value } : current)} />
              </label>
              <label>
                <span>Category</span>
                <select value={draft.category} onChange={(event) => setDraft((current) => current ? { ...current, category: event.target.value as PrototypeWardrobeItem["category"] } : current)}>
                  {["Top", "Bottom", "Shoes", "Accessory", "Outerwear", "Dress"].map((option) => (
                    <option key={option} value={option}>{option}</option>
                  ))}
                </select>
              </label>
              <label>
                <span>Color</span>
                <input value={draft.color} onChange={(event) => setDraft((current) => current ? { ...current, color: event.target.value } : current)} />
              </label>
              <label>
                <span>Material</span>
                <input value={draft.material} onChange={(event) => setDraft((current) => current ? { ...current, material: event.target.value } : current)} />
              </label>
              <label>
                <span>Season</span>
                <input value={draft.season} onChange={(event) => setDraft((current) => current ? { ...current, season: event.target.value } : current)} />
              </label>
              <label>
                <span>Occasion</span>
                <input value={draft.occasion} onChange={(event) => setDraft((current) => current ? { ...current, occasion: event.target.value } : current)} />
              </label>
              <label className="wardrobe-edit-grid-wide">
                <span>Tags</span>
                <input value={draft.tags} onChange={(event) => setDraft((current) => current ? { ...current, tags: event.target.value } : current)} />
              </label>
            </div>

            <div className="wardrobe-edit-actions">
              <button className="btn" type="button" onClick={handleSaveItem}>
                Save changes
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </main>
  );
}
