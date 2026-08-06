import type { WardrobeItemOut } from "../types/api";
import { wardrobeImageUrl } from "../api/wardrobe";

type CategoryFilter = WardrobeItemOut["category"] | "all";

interface WardrobeGridProps {
  items: WardrobeItemOut[];
  searchQuery: string;
  activeCategory: CategoryFilter;
  onSearchChange: (value: string) => void;
  onCategoryChange: (value: CategoryFilter) => void;
  onReset: () => void;
  onSelect: (item: WardrobeItemOut) => void;
}

const categories: Array<{ value: CategoryFilter; label: string }> = [
  { value: "all", label: "All" },
  { value: "top", label: "Tops" },
  { value: "bottom", label: "Bottoms" },
  { value: "shoes", label: "Shoes" },
  { value: "accessory", label: "Accessories" },
  { value: "dress", label: "Dresses" },
];

function imageVersion(item: WardrobeItemOut): string {
  return `${item.status}-${item.embedding_id ?? item.id}`;
}

function statusLabel(status: WardrobeItemOut["status"]): string {
  if (status === "processing") return "Processing…";
  if (status === "failed") return "Failed";
  return "Ready";
}

function statusClassName(status: WardrobeItemOut["status"]): string {
  if (status === "processing") return "wardrobe-status wardrobe-status-processing";
  if (status === "failed") return "wardrobe-status wardrobe-status-failed";
  return "wardrobe-status";
}

export function WardrobeGrid({
  items,
  searchQuery,
  activeCategory,
  onSearchChange,
  onCategoryChange,
  onReset,
  onSelect,
}: WardrobeGridProps) {
  const query = searchQuery.trim().toLowerCase();
  const filteredItems = items.filter((item) => {
    const categoryMatch = activeCategory === "all" || item.category === activeCategory;
    const searchMatch =
      !query ||
      [item.name, item.category, item.color, item.material, item.season, ...item.occasion_tags]
        .filter((value): value is string => Boolean(value))
        .some((value) => value.toLowerCase().includes(query));

    return categoryMatch && searchMatch;
  });

  return (
    <section className="wardrobe-panel wardrobe-grid-panel" aria-labelledby="wardrobe-grid-title">
      <div className="wardrobe-toolbar">
        <div className="wardrobe-search">
          <span aria-hidden="true">⌕</span>
          <input
            type="search"
            placeholder="Search items..."
            value={searchQuery}
            onChange={(event) => onSearchChange(event.target.value)}
          />
          <button
            className="wardrobe-refresh-button"
            type="button"
            onClick={onReset}
            title="Refresh wardrobe"
            aria-label="Refresh wardrobe"
          >
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
              <path d="M3 3v5h5" />
              <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
              <path d="M16 21h5v-5" />
            </svg>
          </button>
        </div>
      </div>

      <div className="wardrobe-chip-row" aria-label="Category filters">
        {categories.map((category) => (
          <button
            className="wardrobe-chip"
            data-active={activeCategory === category.value}
            key={category.value}
            type="button"
            onClick={() => onCategoryChange(category.value)}
          >
            {category.label}
          </button>
        ))}
      </div>

      {filteredItems.length === 0 ? (
        <div className="wardrobe-state">
          <p>No wardrobe items found.</p>
        </div>
      ) : (
        <div className="wardrobe-grid">
          {filteredItems.map((item) => (
            <article className="wardrobe-card" key={item.id}>
              <button className="wardrobe-card-trigger" type="button" onClick={() => onSelect(item)}>
                <div className="wardrobe-card-image">
                  <img src={wardrobeImageUrl(item.image_path, imageVersion(item))} alt={item.name ?? item.category ?? "Wardrobe item"} />
                  <span className={statusClassName(item.status)}>
                    {statusLabel(item.status)}
                  </span>
                </div>
              </button>

              <div className="wardrobe-card-body">
                <h3>{item.name ?? item.category ?? "Untitled item"}</h3>
                <p>{item.category ?? "Uncategorized"}</p>
                <div className="wardrobe-card-tags">
                  {item.occasion_tags.slice(0, 2).map((tag) => (
                    <span key={tag}>{tag}</span>
                  ))}
                  {item.color ? <span>{item.color}</span> : null}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
