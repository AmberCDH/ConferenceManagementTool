import type { KeyboardEvent } from 'react';

export type Tab = {
  id: string;
  label: string;
};

type TabsProps = {
  tabs: readonly Tab[];
  active: string;
  onChange: (id: string) => void;
  label: string;
  idPrefix: string;
};

export default function Tabs({ tabs, active, onChange, label, idPrefix }: TabsProps) {
  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (step === 0) return;
    event.preventDefault();
    const nextIndex = (index + step + tabs.length) % tabs.length;
    onChange(tabs[nextIndex].id);
    event.currentTarget.parentElement
      ?.querySelectorAll<HTMLButtonElement>('[role="tab"]')
      [nextIndex]?.focus();
  }

  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {tabs.map(({ id, label: tabLabel }, index) => (
        <button
          key={id}
          type="button"
          role="tab"
          id={`${idPrefix}-${id}`}
          className="tab"
          aria-selected={active === id}
          aria-controls={`${idPrefix}-${id}-panel`}
          tabIndex={active === id ? 0 : -1}
          onClick={() => onChange(id)}
          onKeyDown={(event) => handleKeyDown(event, index)}
        >
          {tabLabel}
        </button>
      ))}
    </div>
  );
}
