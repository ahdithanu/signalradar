interface ScoreBadgeProps {
  score: number;
}

const ScoreBadge = ({ score }: ScoreBadgeProps) => {
  // Below 60 the number keeps full-strength text: the score is the figure the
  // user ranks by, so it must stay readable even without a highlight colour.
  const color = score >= 80 ? "bg-success text-success-foreground"
    : score >= 60 ? "bg-primary text-primary-foreground"
    : "bg-secondary text-foreground";

  return (
    <span className={`inline-block font-mono tabular-nums text-sm font-semibold px-2 py-0.5 rounded ${color}`}>
      {score}
    </span>
  );
};

export default ScoreBadge;
