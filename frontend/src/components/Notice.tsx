import type { ReactNode } from 'react';
import Icon from './Icon';

type NoticeProps = {
  tone?: 'info' | 'error';
  children: ReactNode;
};

export default function Notice({ tone = 'info', children }: NoticeProps) {
  return (
    <div className={`notice notice-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      <Icon name="info" size={18} />
      <div>{children}</div>
    </div>
  );
}
