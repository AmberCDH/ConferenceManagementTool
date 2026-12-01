import Button from '../../components/Button';
import Icon from '../../components/Icon';
import { formatBytes } from './submission';

type PdfPreviewProps = {
  fileName: string;
  fileSize: number;
  disabled?: boolean;
  onChange: () => void;
};

export default function PdfPreview({ fileName, fileSize, disabled = false, onChange }: PdfPreviewProps) {
  return (
    <aside className="pdf-preview" aria-labelledby="pdf-preview-title">
      <h2 id="pdf-preview-title">PDF Preview</h2>
      <div className="pdf-preview-body">
        <Icon name="file" size={78} />
        <p className="pdf-name">{fileName}</p>
        <p className="pdf-size">({formatBytes(fileSize)})</p>
      </div>
      <Button variant="secondary" onClick={onChange} disabled={disabled}>Change File</Button>
    </aside>
  );
}
