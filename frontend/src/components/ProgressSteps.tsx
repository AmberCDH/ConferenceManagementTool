import Icon from './Icon';

export type StepStatus = 'done' | 'active' | 'pending';

export type ProgressStep = {
  label: string;
  detail: string;
  status: StepStatus;
};

type ProgressStepsProps = {
  steps: readonly ProgressStep[];
  label: string;
};

export default function ProgressSteps({ steps, label }: ProgressStepsProps) {
  return (
    <ol className="steps" aria-label={label}>
      {steps.map(({ label: stepLabel, detail, status }) => (
        <li key={stepLabel} className={`step ${status}`} aria-current={status === 'active' ? 'step' : undefined}>
          <span className="step-marker" aria-hidden="true">
            {status === 'done' && <Icon name="check" size={16} />}
          </span>
          <div>
            <p className="step-label">{stepLabel}</p>
            <p className="step-detail">{detail}</p>
            <span className="visually-hidden">
              {status === 'done' ? ' completed' : status === 'active' ? ' in progress' : ' not started'}
            </span>
          </div>
        </li>
      ))}
    </ol>
  );
}
