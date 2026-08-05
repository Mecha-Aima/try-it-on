import { useMemo, useState } from "react";
import { WardrobeGrid } from "../components/WardrobeGrid";
import { type PrototypeWardrobeItem, WARDROBE } from "../prototypeData";
import "./Wardrobe.css";

type EditableCategory = PrototypeWardrobeItem["category"];

const defaultWardrobe = WARDROBE.map((item) => ({ ...item, tags: [...item.tags] }));

const suggestedPairingMap: Record<string, string[]> = {
  w13: ["w21", "w17", "w8"],
  w14: ["w1", "w18", "w9"],
  w15: ["w13", "w17", "w8"],
  w16: ["w19", "w3", "w9"],
  w17: ["w15", "w13", "w8"],
  w18: ["w14", "w1", "w9"],
  w19: ["w1", "w18", "w3"],
  w20: ["w13", "w17", "w8"],
  w21: ["w14", "w18", "w9"],
};

interface EditDraft {
  id: string;
  name: string;
  category: EditableCategory;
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

export default function Wardrobe() {
  const [items, setItems] = useState<PrototypeWardrobeItem[]>(defaultWardrobe);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeCategory, setActiveCategory] = useState<EditableCategory | "All">("All");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<EditDraft | null>(null);

  const selectedItem = items.find((item) => item.id === selectedId) ?? null;

  const pairingItems = useMemo(() => {
    if (!selectedItem) return [];
    const sourceIds = suggestedPairingMap[selectedItem.id] ?? items.filter((item) => item.id !== selectedItem.id).slice(0, 3).map((item) => item.id);
    return sourceIds
      .map((id) => items.find((item) => item.id === id))
      .filter((item): item is PrototypeWardrobeItem => Boolean(item));
  }, [items, selectedItem]);

  const handleReset = () => {
    setItems(defaultWardrobe);
    setSearchQuery("");
    setActiveCategory("All");
    setSelectedId(null);
    setEditingId(null);
    setDraft(null);
  };

  const handleSelect = (item: PrototypeWardrobeItem) => {
    setSelectedId(item.id);
    setEditingId(null);
    setDraft(null);
  };

  const handleEdit = (item: PrototypeWardrobeItem) => {
    setSelectedId(item.id);
    setEditingId(item.id);
    setDraft(createDraft(item));
  };

  const handleDelete = (item: PrototypeWardrobeItem) => {
    setItems((current) => current.filter((entry) => entry.id !== item.id));
    if (selectedId === item.id) {
      setSelectedId(null);
      setEditingId(null);
      setDraft(null);
    }
  };

  const handleSave = () => {
    if (!draft) return;

    setItems((current) =>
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
              tags: draft.tags
                .split(",")
                .map((tag) => tag.trim())
                .filter(Boolean),
            }
          : item,
      ),
    );

    setEditingId(null);
    setDraft(null);
  };

  return (
    <main className="wardrobe-page">
      {!selectedItem ? (
        <>
          <header className="topbar wardrobe-topbar">
            <div>
              <h1>My Wardrobe</h1>
              <p>{items.length} items · auto-tagged</p>
            </div>
          </header>

          <div className="wardrobe-layout">
            <WardrobeGrid
              items={items}
              searchQuery={searchQuery}
              activeCategory={activeCategory}
              onSearchChange={setSearchQuery}
              onCategoryChange={setActiveCategory}
              onReset={handleReset}
              onSelect={handleSelect}
            />
          </div>
        </>
      ) : (
        <>
          <header className="topbar wardrobe-topbar">
            <div>
              <h1>{selectedItem.name}</h1>
              <p>{selectedItem.category} · Added {selectedItem.addedOn}</p>
            </div>
            <div className="wardrobe-detail-actions">
              <button className="btn secondary" type="button" onClick={() => handleEdit(selectedItem)}>
                Edit
              </button>
              <button className="btn ghost wardrobe-delete-button" type="button" onClick={() => handleDelete(selectedItem)}>
                Delete
              </button>
              <button className="btn" type="button" onClick={() => setSelectedId(null)}>
                Back
              </button>
            </div>
          </header>

          <div className="wardrobe-detail-layout">
            <section>
              <div className="wardrobe-detail-image">
                <img src={selectedItem.image} alt={selectedItem.name} />
              </div>
            </section>

            <section className="wardrobe-detail-info">
              <div className="wardrobe-card-tags wardrobe-detail-tags">
                {selectedItem.tags.map((tag) => (
                  <span key={tag}>{tag}</span>
                ))}
              </div>

              <h2>{selectedItem.name}</h2>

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

              <div className="wardrobe-pairings">
                <p className="wardrobe-eyebrow">Pairs well with</p>
                <div className="wardrobe-pairings-grid">
                  {pairingItems.map((item) => (
                    <button className="wardrobe-pairing-card" key={item.id} type="button" onClick={() => handleSelect(item)}>
                      <div className="wardrobe-pairing-image">
                        <img src={item.image} alt={item.name} />
                      </div>
                      <span>{item.name}</span>
                    </button>
                  ))}
                </div>
              </div>
            </section>
          </div>
        </>
      )}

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
                <select value={draft.category} onChange={(event) => setDraft((current) => current ? { ...current, category: event.target.value as EditableCategory } : current)}>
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
              <label>
                <span>Added on</span>
                <input value={selectedItem?.addedOn ?? ""} readOnly />
              </label>
              <label className="wardrobe-edit-grid-wide">
                <span>Tags</span>
                <input value={draft.tags} onChange={(event) => setDraft((current) => current ? { ...current, tags: event.target.value } : current)} />
              </label>
            </div>

            <div className="wardrobe-edit-actions">
              <button className="btn" type="button" onClick={handleSave}>
                Save changes
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </main>
  );
}
