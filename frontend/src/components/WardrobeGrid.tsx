import type { PrototypeWardrobeItem } from "../prototypeData";

interface WardrobeGridProps {
  items: PrototypeWardrobeItem[];
  searchQuery: string;
  activeCategory: PrototypeWardrobeItem["category"] | "All";
  onSearchChange: (value: string) => void;
  onCategoryChange: (value: PrototypeWardrobeItem["category"] | "All") => void;
  onReset: () => void;
  onSelect: (item: PrototypeWardrobeItem) => void;
}

const categories: Array<{ value: PrototypeWardrobeItem["category"] | "All"; label: string }> = [
  { value: "All", label: "All" },
  { value: "Top", label: "Tops" },
  { value: "Bottom", label: "Bottoms" },
  { value: "Shoes", label: "Shoes" },
  { value: "Accessory", label: "Accessories" },
  { value: "Dress", label: "Dresses" },
  { value: "Outerwear", label: "Outerwear" },
];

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
    const categoryMatch = activeCategory === "All" || item.category === activeCategory;
    const searchMatch =
      !query ||
      [
        item.name,
        item.category,
        item.color,
        item.material,
        item.season,
        item.occasion,
        ...item.tags,
      ].some((value) => value.toLowerCase().includes(query));

    return categoryMatch && searchMatch;
  });

  return (
    <section className="wardrobe-panel wardrobe-grid-panel" aria-labelledby="wardrobe-grid-title">
      <div className="wardrobe-toolbar">
        <label className="wardrobe-search">
          <span aria-hidden="true">⌕</span>
          <input
            type="search"
            placeholder="Search items..."
            value={searchQuery}
            onChange={(event) => onSearchChange(event.target.value)}
          />
        </label>
        <button className="wardrobe-ghost-button" type="button" onClick={onReset}>
          Reset wardrobe
        </button>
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
                  <img src={item.image} alt={item.name} />
                  <span className="wardrobe-status">Ready</span>
                </div>
              </button>

              <div className="wardrobe-card-body">
                <h3>{item.name}</h3>
                <p>{item.category}</p>
                <div className="wardrobe-card-tags">
                  {item.tags.slice(0, 2).map((tag) => (
                    <span key={tag}>{tag}</span>
                  ))}
                  <span>{item.color}</span>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
