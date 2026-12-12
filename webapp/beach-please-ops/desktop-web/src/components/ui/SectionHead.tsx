interface SectionHeadProps {
  tag: string;
  title: string;
}

export default function SectionHead({ tag, title }: SectionHeadProps) {
  return (
    <div className="section-head">
      <span className="section-tag">{tag}</span>
      <h2 className="section-title">{title}</h2>
    </div>
  );
}
