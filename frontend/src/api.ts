// Keep requests here so authentication can be added in one place later.
export async function getReadiness(): Promise<boolean> {
  const response = await fetch('/api/ready', {
    signal: AbortSignal.timeout(5000),
    headers: { Accept: 'application/json' },
  });

  if (!response.ok) return false;
  const data: unknown = await response.json();
  return typeof data === 'object' && data !== null
    && 'status' in data && data.status === 'ok';
}
