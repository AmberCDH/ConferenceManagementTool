import { useId, useRef, useState } from 'react';
import type { DragEvent } from 'react';
import Icon from './Icon';

type FileDropProps = {
  title: string;
  action: string;
  hint: string;
  accept: string;
  disabled?: boolean;
  inputId?: string;
  onFile: (file: File) => void;
};

export default function FileDrop({ title, action, hint, accept, disabled = false, inputId, onFile }: FileDropProps) {
  const generatedId = useId();
  const fileInputId = inputId ?? generatedId;
  const [dragging, setDragging] = useState(false);
  const dragDepth = useRef(0);

  function handleDragEnter(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    dragDepth.current += 1;
    if (!disabled) setDragging(true);
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    dragDepth.current = Math.max(0, dragDepth.current - 1);
    if (dragDepth.current === 0) setDragging(false);
  }

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    dragDepth.current = 0;
    setDragging(false);
    const dropped = event.dataTransfer.files[0];
    if (!disabled && dropped) onFile(dropped);
  }

  return (
    <div
      className={`file-drop${dragging ? ' is-dragging' : ''}${disabled ? ' is-disabled' : ''}`}
      onDragEnter={handleDragEnter}
      onDragLeave={handleDragLeave}
      onDragOver={handleDragOver}
      onDrop={handleDrop}
    >
      <Icon name="upload" size={54} />
      <p className="file-drop-title">{title}</p>
      <p className="file-drop-or">or</p>
      <label className="button button-secondary file-drop-action" htmlFor={fileInputId}>
        {action}
        <input
          id={fileInputId}
          className="file-input"
          type="file"
          accept={accept}
          disabled={disabled}
          onChange={(event) => {
            const chosen = event.target.files?.[0];
            event.target.value = '';
            if (chosen) onFile(chosen);
          }}
        />
      </label>
      <p className="file-drop-hint">{hint}</p>
    </div>
  );
}
