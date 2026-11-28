import { useId } from 'react';
import type { ConferenceDeadlines, FieldErrors } from './conferenceApi';
import { deadlineFields } from './deadlines';

const localTimeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;

export default function DeadlineFields({ errors, values, disabled = false }: {
  errors: FieldErrors;
  values?: ConferenceDeadlines;
  disabled?: boolean;
}) {
  const id = useId();
  return (
    <fieldset className="conference-deadlines" disabled={disabled} aria-describedby={id + '-timezone'}>
      <legend>Deadlines</legend>
      <p id={id + '-timezone'}>Enter deadlines in your local time ({localTimeZone}).</p>
      {deadlineFields.map(({ name, label }) => {
        const errorId = id + '-' + name;
        return (
          <div key={name}>
            <label>
              {label}
              <input type="datetime-local" name={name} defaultValue={values?.[name]} required
                aria-invalid={Boolean(errors[name])} aria-describedby={errors[name] ? errorId : undefined} />
            </label>
            {errors[name] && <p id={errorId} className="field-error">{errors[name]}</p>}
          </div>
        );
      })}
    </fieldset>
  );
}
