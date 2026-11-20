export default function SeasonTabs({
  seasons,
  selected,
  onSelect,
}: {
  seasons: number
  selected: number
  onSelect: (season: number) => void
}) {
  return (
    <div className="season-tabs">
      {Array.from({ length: seasons }, (_, index) => index + 1).map((season) => (
        <button
          key={season}
          type="button"
          className={season === selected ? 'active' : ''}
          onClick={() => onSelect(season)}
        >
          Season {season}
        </button>
      ))}
    </div>
  )
}
