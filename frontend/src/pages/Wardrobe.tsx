import { useCallback, useEffect, useMemo, useState } from "react";
import { WardrobeGrid } from "../components/WardrobeGrid";
import { WardrobeUploader } from "../components/WardrobeUploader";
import { deleteWardrobeItem, listWardrobeItems, updateWardrobeItem, wardrobeImageUrl } from "../api/wardrobe";
import type { GarmentCategory, OccasionTag, WardrobeItemOut } from "../types/api";
import "./Wardrobe.css";

type CategoryFilter = GarmentCategory | null | "all";

const ALL_CATEGORIES: GarmentCategory[] = ["top", "bottom", "dress", "shoes", "accessory"];
const ALL_OCCASIONS: OccasionTag[] = ["work", "casual", "formal", "party", "sport"];

function imageVersion(item: WardrobeItemOut): string {
  return `${item.status}-${item.embedding_id ?? item.id}`;
}

interface EditDraft {
  id: string;
  name: string;
  category: GarmentCategory | "";
  color: string;
  material: string;
  season: string;
  occasion_tags: OccasionTag[];
}

function createDraft(item: WardrobeItemOut): EditDraft {
  return {
    id: item.id,
    name: item.name ?? "",
    category: item.category ?? "",
    color: item.color ?? "",
    material: item.material ?? "",
    season: item.season ?? "",
    occasion_tags: [...item.occasion_tags],
  };
}

export default function Wardrobe() {
  const [items, setItems] = useState<WardrobeItemOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeCategory, setActiveCategory] = useState<CategoryFilter>("all");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draft, setDraft] = useState<EditDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const refresh = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true);
    setLoadError(null);
    try {
      const res = await listWardrobeItems();
      setItems(res.items);
    } catch (error) {
      if (showLoading) {
        setLoadError(error instanceof Error ? error.message : "Failed to load wardrobe");
      }
    } finally {
      if (showLoading) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh(true);
  }, [refresh]);

  const hasProcessingItems = useMemo(
    () => items.some((item) => item.status === "processing"),
    [items],
  );

  useEffect(() => {
    if (!hasProcessingItems) return;

    const intervalId = setInterval(() => {
      void refresh(false);
    }, 3000);

    return () => clearInterval(intervalId);
  }, [hasProcessingItems, refresh]);

  const selectedItem = items.find((item) => item.id === selectedId) ?? null;

  // Auto-tagging is the pipeline's job — there is no "pairing" metadata from the
  // backend yet, so this is a lightweight client-side fallback (excludes selected item).
  const pairingItems = useMemo(() => {
    if (!selectedItem) return [];
    return items.filter((item) => item.id !== selectedItem.id).slice(0, 3);
  }, [items, selectedItem]);

  const handleUploaded = (item: WardrobeItemOut) => {
    setItems((current) => [item, ...current]);
  };

  const handleSelect = (item: WardrobeItemOut) => {
    setSelectedId(item.id);
    setEditingId(null);
    setDraft(null);
  };

  const handleEdit = (item: WardrobeItemOut) => {
    setSelectedId(item.id);
    setEditingId(item.id);
    setDraft(createDraft(item));
    setSaveError(null);
  };

  const handleDelete = async (item: WardrobeItemOut) => {
    try {
      await deleteWardrobeItem(item.id);
      setItems((current) => current.filter((entry) => entry.id !== item.id));
      if (selectedId === item.id) {
        setSelectedId(null);
        setEditingId(null);
        setDraft(null);
      }
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Failed to delete item");
    }
  };

  const handleSave = async () => {
    if (!draft) return;
    setSaving(true);
    setSaveError(null);

    try {
      const updated = await updateWardrobeItem(draft.id, {
        name: draft.name.trim() || null,
        category: draft.category || null,
        color: draft.color.trim() || null,
        material: draft.material.trim() || null,
        season: draft.season.trim() || null,
        occasion_tags: draft.occasion_tags,
      });

      setItems((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      setEditingId(null);
      setDraft(null);
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "Failed to save changes");
    } finally {
      setSaving(false);
    }
  };

  const toggleOccasion = (tag: OccasionTag) => {
    setDraft((current) => {
      if (!current) return current;
      const has = current.occasion_tags.includes(tag);
      return {
        ...current,
        occasion_tags: has
          ? current.occasion_tags.filter((t) => t !== tag)
          : [...current.occasion_tags, tag],
      };
    });
  };

  return (
    <main className="wardrobe-page">
      {!selectedItem ? (
        <>
          <header className="topbar wardrobe-topbar">
            <div>
              <h1>My Wardrobe</h1>
              <p>{loading ? "Loading…" : `${items.length} items · auto-tagged`}</p>
            </div>
          </header>

          <div className="wardrobe-layout">
            <WardrobeUploader onUploaded={handleUploaded} />

            {loadError ? <p className="wardrobe-error">{loadError}</p> : null}

            <WardrobeGrid
              items={items}
              searchQuery={searchQuery}
              activeCategory={activeCategory}
              onSearchChange={setSearchQuery}
              onCategoryChange={setActiveCategory}
              onReset={() => void refresh()}
              onSelect={handleSelect}
            />
          </div>
        </>
      ) : (
        <>
          <header className="topbar wardrobe-topbar">
            <div>
              <h1>{selectedItem.name ?? selectedItem.category ?? "Untitled item"}</h1>
              <p>
                {selectedItem.category ?? "Uncategorized"} · Added{" "}
                {new Date(selectedItem.created_at).toLocaleDateString()}
              </p>
            </div>
            <div className="wardrobe-detail-actions">
              <button className="btn secondary" type="button" onClick={() => handleEdit(selectedItem)}>
                Edit / Override tags
              </button>
              <button
                className="btn ghost wardrobe-delete-button"
                type="button"
                onClick={() => void handleDelete(selectedItem)}
              >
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
                <img
                  src={wardrobeImageUrl(selectedItem.image_path, imageVersion(selectedItem))}
                  alt={selectedItem.name ?? selectedItem.category ?? "Wardrobe item"}
                />
              </div>
            </section>

            <section className="wardrobe-detail-info">
              <div className="wardrobe-card-tags wardrobe-detail-tags">
                {selectedItem.occasion_tags.map((tag) => (
                  <span key={tag}>{tag}</span>
                ))}
              </div>

              <h2>{selectedItem.name ?? selectedItem.category ?? "Untitled item"}</h2>

              <div className="wardrobe-detail-panel">
                {[
                  ["Status", selectedItem.status],
                  ["Category", selectedItem.category ?? "Not yet tagged"],
                  ["Color", selectedItem.color ?? "Not yet tagged"],
                  ["Material", selectedItem.material ?? "Not set"],
                  ["Season", selectedItem.season ?? "Not set"],
                  ["Added on", new Date(selectedItem.created_at).toLocaleDateString()],
                ].map(([label, value]) => (
                  <div className="wardrobe-detail-row" key={label}>
                    <span>{label}</span>
                    <strong>{value}</strong>
                  </div>
                ))}
              </div>

              <div className="wardrobe-pairings">
                <p className="wardrobe-eyebrow">Other items in your closet</p>
                <div className="wardrobe-pairings-grid">
                  {pairingItems.map((item) => (
                    <button className="wardrobe-pairing-card" key={item.id} type="button" onClick={() => handleSelect(item)}>
                      <div className="wardrobe-pairing-image">
                        <img src={wardrobeImageUrl(item.image_path)} alt={item.name ?? item.category ?? "Wardrobe item"} />
                      </div>
                      <span>{item.name ?? item.category ?? "Untitled item"}</span>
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
                <p className="wardrobe-eyebrow">Override auto-generated tags</p>
                <h2>{draft.name || "Edit item"}</h2>
              </div>
              <button
                className="wardrobe-ghost-button"
                type="button"
                onClick={() => {
                  setEditingId(null);
                  setDraft(null);
                  setSaveError(null);
                }}
              >
                Cancel
              </button>
            </div>

            <p className="wardrobe-edit-hint">
              Disagree with the AI's tags? Correct them below — these become permanent overrides.
            </p>

            <div className="wardrobe-edit-grid">
              <label>
                <span>Name</span>
                <input
                  value={draft.name}
                  onChange={(event) => setDraft((current) => (current ? { ...current, name: event.target.value } : current))}
                />
              </label>
              <label>
                <span>Category</span>
                <select
                  value={draft.category}
                  onChange={(event) =>
                    setDraft((current) => (current ? { ...current, category: event.target.value as GarmentCategory } : current))
                  }
                >
                  <option value="">Unset</option>
                  {ALL_CATEGORIES.map((option) => (
                    <option key={option} value={option}>
                      {option}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <span>Color</span>
                <input
                  value={draft.color}
                  onChange={(event) => setDraft((current) => (current ? { ...current, color: event.target.value } : current))}
                />
              </label>
              <label>
                <span>Material</span>
                <input
                  value={draft.material}
                  onChange={(event) => setDraft((current) => (current ? { ...current, material: event.target.value } : current))}
                />
              </label>
              <label>
                <span>Season</span>
                <input
                  value={draft.season}
                  onChange={(event) => setDraft((current) => (current ? { ...current, season: event.target.value } : current))}
                />
              </label>
              <label className="wardrobe-edit-grid-wide">
                <span>Occasion tags</span>
                <div className="wardrobe-chip-row">
                  {ALL_OCCASIONS.map((tag) => (
                    <button
                      key={tag}
                      type="button"
                      className="wardrobe-chip"
                      data-active={draft.occasion_tags.includes(tag)}
                      onClick={() => toggleOccasion(tag)}
                    >
                      {tag}
                    </button>
                  ))}
                </div>
              </label>
            </div>

            {saveError ? <p className="wardrobe-error">{saveError}</p> : null}

            <div className="wardrobe-edit-actions">
              <button className="btn" type="button" disabled={saving} onClick={() => void handleSave()}>
                {saving ? "Saving…" : "Save changes"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </main>
  );
}
