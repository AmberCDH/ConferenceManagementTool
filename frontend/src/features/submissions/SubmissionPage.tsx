import { useEffect, useRef, useState } from 'react';
import { keycloak } from '../../auth';
import Button from '../../components/Button';
import FileDrop from '../../components/FileDrop';
import Icon from '../../components/Icon';
import Notice from '../../components/Notice';
import ProgressSteps, { type ProgressStep } from '../../components/ProgressSteps';
import PaperDetailsForm from './PaperDetailsForm';
import {
  PaperApiError,
  extractMetadata,
  submitPaper,
  uploadPdf,
  type PaperFields,
  type SubmittedPaper,
} from './paperApi';
import {
  EMPTY_FIELDS,
  fieldsFromMetadata,
  formatBytes,
  formatSubmittedAt,
  payloadFrom,
  pdfProblem,
} from './submission';

type Stage = 'upload' | 'processing' | 'review' | 'edit' | 'done';

type Phase = 'uploading' | 'extracting';

const PHASE_PROGRESS: Record<Phase, number> = { uploading: 20, extracting: 65 };

function processingSteps(phase: Phase): ProgressStep[] {
  if (phase === 'uploading') {
    return [
      { label: 'Uploading file', detail: 'Sending your PDF to the server.', status: 'active' },
      { label: 'Extracting metadata', detail: 'Using AI to read your paper.', status: 'pending' },
      { label: 'Preparing form', detail: 'Almost there.', status: 'pending' },
    ];
  }
  return [
    { label: 'File uploaded', detail: 'Your PDF has been received.', status: 'done' },
    { label: 'Extracting metadata', detail: 'Using AI to read your paper.', status: 'active' },
    { label: 'Preparing form', detail: 'Almost there.', status: 'pending' },
  ];
}

function messageFor(cause: unknown): string {
  if (cause instanceof PaperApiError) return cause.message;
  return 'The request could not be completed. Please try again.';
}

export default function SubmissionPage() {
  const [stage, setStage] = useState<Stage>('upload');
  const [file, setFile] = useState<File | null>(null);
  const [pdf, setPdf] = useState('');
  const [fields, setFields] = useState<PaperFields>(EMPTY_FIELDS);
  const [phase, setPhase] = useState<Phase>('uploading');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState<SubmittedPaper | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const authenticated = keycloak.authenticated;

  useEffect(() => () => abortRef.current?.abort(), []);

  function chooseFile(chosen: File) {
    const problem = pdfProblem(chosen);
    if (problem) {
      setError(problem);
      return;
    }
    setError('');
    setFile(chosen);
    setPdf('');
  }

  async function startProcessing() {
    if (!file) return;
    const controller = new AbortController();
    abortRef.current = controller;
    setError('');
    setPhase('uploading');
    setStage('processing');
    try {
      const reference = await uploadPdf(file, controller.signal);
      if (controller.signal.aborted) return;
      setPdf(reference);
      setPhase('extracting');
      const metadata = await extractMetadata(reference, controller.signal);
      if (controller.signal.aborted) return;
      setFields(fieldsFromMetadata(metadata));
      setStage('review');
    } catch (cause) {
      if (controller.signal.aborted) return;
      setError(messageFor(cause));
      setStage('upload');
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
    }
  }

  function cancelProcessing() {
    abortRef.current?.abort();
    abortRef.current = null;
    setPhase('uploading');
    setStage('upload');
  }

  function changeFile() {
    setPdf('');
    setError('');
    setStage('upload');
  }

  async function submit(values: PaperFields) {
    if (!pdf) {
      setStage('upload');
      setError('Choose the PDF again before submitting.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      const paper = await submitPaper(pdf, payloadFrom(values));
      setSubmitted(paper);
      setStage('done');
    } catch (cause) {
      setError(messageFor(cause));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="feature-page submission" aria-label="Paper submission">
      <a className="back-link" href="#home">← Back to home</a>

      {stage === 'upload' && (
        <div className="paper-card">
          <div className="paper-card-head">
            <h1>Submit a Paper</h1>
            <p className="paper-card-sub">Upload your paper and let AI help you fill in the submission form.</p>
          </div>
          <div className="paper-card-body">
            {!authenticated && (
              <Notice tone="info">
                Paper submission needs a login. <button className="link-button" onClick={() => keycloak.login()}>Log in</button> to continue.
              </Notice>
            )}
            {error && <Notice tone="error">{error}</Notice>}
            <FileDrop
              title="Drag and drop your PDF here"
              action="Choose File"
              hint="Supported format: PDF (max 10 MB)"
              accept="application/pdf,.pdf"
              disabled={!authenticated}
              inputId="paper-pdf"
              onFile={chooseFile}
            />
            {file && (
              <div className="chosen-file">
                <span className="chosen-file-name">
                  <Icon name="file" size={20} />
                  <span>{file.name}</span>
                  <span className="chosen-file-size">{formatBytes(file.size)}</span>
                </span>
                <label className="button button-secondary" htmlFor="paper-pdf">Replace</label>
              </div>
            )}
          </div>
          <div className="paper-card-foot">
            <span />
            <Button onClick={() => void startProcessing()} disabled={!file || !authenticated}>
              Next <Icon name="arrow-right" size={16} />
            </Button>
          </div>
        </div>
      )}

      {stage === 'processing' && (
        <div className="paper-card" aria-busy="true">
          <div className="paper-card-head">
            <h1>Processing Your Paper</h1>
            <p className="paper-card-sub">
              Our AI is extracting information from your PDF. This may take a moment.
            </p>
          </div>
          <div className="paper-card-body">
            <ProgressSteps
              steps={processingSteps(phase)}
              label="Paper processing progress"
            />
            <div className="progress">
              <div className="progress-track" aria-hidden="true">
                <div className="progress-fill" style={{ width: `${PHASE_PROGRESS[phase]}%` }} />
              </div>
              <p className="progress-meta" role="status">
                {phase === 'uploading'
                  ? 'Uploading your PDF…'
                  : 'Extracting metadata… This may take a few seconds.'}
              </p>
            </div>
          </div>
          <div className="paper-card-foot">
            <Button variant="secondary" onClick={cancelProcessing}>Cancel</Button>
          </div>
        </div>
      )}

      {stage === 'review' && (
        <div className="paper-card">
          <div className="paper-card-head">
            <h1>Review Extracted Information</h1>
            <p className="paper-card-sub">Please review and edit the extracted metadata before submitting.</p>
          </div>
          <div className="paper-card-body">
            {error && <Notice tone="error">{error}</Notice>}
            <Notice tone="info">
              AI-extracted information may be incomplete or incorrect. Please verify the details.
            </Notice>
            <h2 className="paper-section-title">Paper Details</h2>
            <dl className="paper-details">
              <Detail label="Title" value={fields.title} required />
              <Detail label="Abstract" value={fields.abstract} required />
              <Detail label="Authors" value={fields.authors} />
              <Detail label="Summary" value={fields.summary} />
              <Detail label="Conclusion" value={fields.conclusion} />
            </dl>
          </div>
          <div className="paper-card-foot">
            <Button variant="secondary" onClick={changeFile}>
              <Icon name="arrow-left" size={16} /> Back
            </Button>
            <Button onClick={() => { setError(''); setStage('edit'); }}>
              Continue <Icon name="arrow-right" size={16} />
            </Button>
          </div>
        </div>
      )}

      {stage === 'edit' && file && (
        <div className="paper-card">
          <div className="paper-card-head">
            <h1>Edit Paper Details</h1>
            <p className="paper-card-sub">Make any changes to the extracted information.</p>
          </div>
          <div className="paper-card-body">
            {error && <Notice tone="error">{error}</Notice>}
            <PaperDetailsForm
              fields={fields}
              submitting={submitting}
              fileName={file.name}
              fileSize={file.size}
              onChange={(field, value) => {
                setFields((current) => ({ ...current, [field]: value }));
                setError('');
              }}
              onBack={() => { setError(''); setStage('review'); }}
              onChangeFile={changeFile}
              onSubmit={(values) => void submit(values)}
            />
          </div>
        </div>
      )}

      {stage === 'done' && submitted && (
        <div className="paper-card">
          <div className="submission-done">
            <div className="done-illustration" aria-hidden="true">
              <svg viewBox="0 0 160 120" className="done-rays" focusable="false">
                <g stroke="currentColor" strokeWidth="3" strokeLinecap="round">
                  <path d="M38 34 47 42" />
                  <path d="M24 58h12" />
                  <path d="M38 84 47 76" />
                  <path d="M122 34 113 42" />
                  <path d="M136 58h-12" />
                  <path d="M122 84 113 76" />
                  <path d="M60 16l4 11" />
                  <path d="M100 16l-4 11" />
                </g>
              </svg>
              <span className="done-mark"><Icon name="check" size={34} /></span>
            </div>
            <h1 className="done-title">Paper Submitted Successfully!</h1>
            <p className="done-sub">Your paper has been submitted to the conference.</p>
            <dl className="done-summary">
              <div>
                <dt>Paper ID</dt>
                <dd className="done-id">#{submitted.id}</dd>
              </div>
              <div>
                <dt>Submission Date</dt>
                <dd>{formatSubmittedAt(submitted.createdAt)}</dd>
              </div>
            </dl>
            <a className="button button-primary done-action" href="#home">Back to Dashboard</a>
          </div>
        </div>
      )}
    </section>
  );
}

function Detail({ label, value, required = false }: { label: string; value: string; required?: boolean }) {
  return (
    <div>
      <dt>
        {label}
        {required && <span className="field-required" aria-hidden="true">*</span>}
      </dt>
      <dd>{value.trim() ? value : <span className="value-empty">Not extracted</span>}</dd>
    </div>
  );
}
