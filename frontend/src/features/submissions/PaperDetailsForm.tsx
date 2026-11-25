import { useState } from 'react';
import type { FormEvent } from 'react';
import Button from '../../components/Button';
import { TextAreaField, TextField } from '../../components/Field';
import Icon from '../../components/Icon';
import type { PaperFields } from './paperApi';
import PdfPreview from './PdfPreview';
import { fieldErrors, type FieldErrors } from './submission';

const FIELD_IDS: Record<keyof PaperFields, string> = {
  title: 'paper-title',
  authors: 'paper-authors',
  abstract: 'paper-abstract',
  summary: 'paper-summary',
  conclusion: 'paper-conclusion',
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
    const first = Object.keys(found)[0] as keyof PaperFields | undefined;
    if (first) {
      setErrors(found);
      document.getElementById(FIELD_IDS[first])?.focus();
      return;
    }
    setErrors({});
    onSubmit(fields);
  }

  return (
    <div className="paper-editor">
      <form className="paper-form" onSubmit={handleSubmit} noValidate aria-labelledby="paper-form-title">
        <h2 id="paper-form-title" className="visually-hidden">Paper details</h2>
        <TextField
          id="paper-title"
          label="Title"
          required
          value={fields.title}
          onChange={(event) => update('title', event.target.value)}
          error={errors.title}
          autoComplete="off"
        />
        <TextField
          id="paper-authors"
          label="Author(s)"
          required
          value={fields.authors}
          onChange={(event) => update('authors', event.target.value)}
          hint="Separate names with commas, as they should appear on the paper."
          error={errors.authors}
          autoComplete="off"
        />
        <TextAreaField
          id="paper-abstract"
          label="Abstract"
          required
          rows={8}
          value={fields.abstract}
          onChange={(event) => update('abstract', event.target.value)}
          error={errors.abstract}
        />
        <TextAreaField
          id="paper-summary"
          label="Summary"
          rows={6}
          value={fields.summary}
          onChange={(event) => update('summary', event.target.value)}
          hint="A short summary of the paper. Leave empty if the abstract already covers it."
          error={errors.summary}
        />
        <TextAreaField
          id="paper-conclusion"
          label="Conclusion"
          rows={6}
          value={fields.conclusion}
          onChange={(event) => update('conclusion', event.target.value)}
          hint="Optional. The main findings and closing remarks."
          error={errors.conclusion}
        />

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
