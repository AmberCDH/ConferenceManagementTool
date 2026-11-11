type HomePageProps = {
  sections: readonly {
    id: string;
    name: string;
    description: string;
  }[];
};

export default function HomePage({ sections }: HomePageProps) {
  return (
    <section className="workspace" aria-labelledby="workspace-title">
      <h1 id="workspace-title">Workspace</h1>
      <div className="workspace-grid">
        {sections.map(({ id, name, description }) => (
          <a key={id} className="workspace-card" href={`#${id}`}>
            <div className="card-top"><h3>{name}</h3><span aria-hidden="true">↗</span></div>
            <p>{description}</p>
          </a>
        ))}
      </div>
    </section>
  );
}
