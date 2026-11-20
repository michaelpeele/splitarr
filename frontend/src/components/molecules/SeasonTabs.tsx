export default function SeasonTabs({
  seasons,
  selected,
  onSelect,
  seasonNumbers = [],
}: {
  seasons: number
  selected: number
  onSelect: (season: number) => void
  seasonNumbers?: number[]
}) {
  const numbers = seasonNumbers.length
    ? seasonNumbers
    : Array.from({ length: Math.max(1, seasons) }, (_, index) => index + 1)

  return (
    <div className="season-tabs">
      {numbers.map((season) => (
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
