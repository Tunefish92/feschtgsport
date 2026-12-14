/** Grey cards in the place of the real ones while a list is loading. */
export function CardSkeletons({ count = 10, className = "cards" }: { count?: number; className?: string }) {
  return (
    <ol className={className} aria-busy="true" aria-label="Wird geladen">
      {Array.from({ length: count }, (_, index) => (
        <li key={index} className="skeleton card-skeleton" />
      ))}
    </ol>
  );
}
