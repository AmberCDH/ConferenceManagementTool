import { useState } from 'react';
import type { FormEvent } from 'react';
import Button from '../../components/Button';
import { TextAreaField, TextField } from '../../components/Field';
import Icon from '../../components/Icon';
import Tabs from '../../components/Tabs';
import type { PaperFields } from './paperApi';
import PdfPreview from './PdfPreview';
import { fieldErrors, type FieldErrors } from './submission';

type TabId = 'general' | 'authors' | 'abstract' | 'additional';

const TABS = [
  { id: 'general', label: 'General' },
  { id: 'authors', label: 'Authors' },
  { id: 'abstract', label: 'Abstract & Summary' },
  { id: 'additional', label: 'Additional Info' },
] as const;

const ERROR_TABS: Record<keyof PaperFields, TabId> = {
  title: 'general',
  abstract: 'general',
  authors: 'authors',
  summary: 'abstract',
  conclusion: 'additional',
};

type PaperDetailsFormProps = {
  fields: PaperFields;
  submitting: boolean;
  fileName: string;
  fileSize: number;
  onChange: (field: keyof PaperFields, value: string) => void;
  onBack: () => void;
  onChangeFile: () => void;
  onSubmit: (fields: PaperFields) => void;
};

export default function PaperDetailsForm({
  fields,
  submitting,
  fileName,
  fileSize,
  onChange,
  onBack,
  onChangeFile,
  onSubmit,
}: PaperDetailsFormProps) {
  const [tab, setTab] = useState<TabId>('general');
  const [errors, setErrors] = useState<FieldErrors>({});

  function update(field: keyof PaperFields, value: string) {
    onChange(field, value);
    setErrors((current) => {
      if (!current[field]) return current;
      const next = { ...current };
      delete next[field];
      return next;
    });
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = fieldErrors(fields);
    if (Object.keys(found).length > 0) {
      setErrors(found);
      setTab(ERROR_TABS[Object.keys(found)[0] as keyof PaperFields]);
      return;
    }
    setErrors({});
    onSubmit(fields);
  }

  function panel(id: TabId) {
    switch (id) {
      case 'general':
        return (
          <>
            <TextField
              id="paper-title"
              label="Title"
              required
              value={fields.title}
              onChange={(event) => update('title', event.target.value)}
              error={errors.title}
              autoComplete="off"
            />
            <TextAreaField
              id="paper-abstract"
              label="Abstract"
              required
              rows={6}
              value={fields.abstract}
              onChange={(event) => update('abstract', event.target.value)}
              error={errors.abstract}
            />
          </>
        );
      case 'authors':
        return (
          <TextField
            id="paper-authors"
            label="Authors"
            value={fields.authors}
            onChange={(event) => update('authors', event.target.value)}
            hint="Separate names with commas, as they should appear on the paper."
            error={errors.authors}
            autoComplete="off"
          />
        );
      case 'abstract':
        return (
          <TextAreaField
            id="paper-summary"
            label="Summary"
            rows={6}
            value={fields.summary}
            onChange={(event) => update('summary', event.target.value)}
            hint="A short summary of the paper. Leave empty if the abstract already covers it."
            error={errors.summary}
          />
        );
      case 'additional':
        return (
          <TextAreaField
            id="paper-conclusion"
            label="Conclusion"
            rows={6}
            value={fields.conclusion}
            onChange={(event) => update('conclusion', event.target.value)}
            hint="Optional. The main findings and closing remarks."
            error={errors.conclusion}
          />
        );
    }
  }

  return (
    <div className="paper-editor">
      <form className="paper-form" onSubmit={handleSubmit} noValidate aria-labelledby="paper-form-title">
        <h2 id="paper-form-title" className="visually-hidden">Paper details</h2>
        <Tabs
          tabs={TABS}
          active={tab}
          onChange={(id) => setTab(id as TabId)}
          label="Paper detail sections"
          idPrefix="paper-tab"
        />

        {TABS.map(({ id }) => (
          <div
            key={id}
            className="tab-panel"
            role="tabpanel"
            id={`paper-tab-${id}-panel`}
            aria-labelledby={`paper-tab-${id}`}
            hidden={tab !== id}
            tabIndex={0}
          >
            {panel(id)}
          </div>
        ))}

        <div className="paper-form-actions">
          <Button variant="secondary" onClick={onBack} disabled={submitting}>
            <Icon name="arrow-left" size={16} /> Back
          </Button>
          <Button type="submit" busy={submitting}>
            {submitting ? 'Submitting…' : 'Submit Paper'}
          </Button>
        </div>
      </form>

      <PdfPreview
        fileName={fileName}
        fileSize={fileSize}
        disabled={submitting}
        onChange={onChangeFile}
      />
    </div>
  );
}
