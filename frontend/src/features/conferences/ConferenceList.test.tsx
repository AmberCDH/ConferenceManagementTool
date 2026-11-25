import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { keycloak, getConferences } = vi.hoisted(() => ({
  keycloak: {
    authenticated: true,
    login: vi.fn(),
  },
  getConferences: vi.fn(),
}));

vi.mock('../../auth', () => ({ keycloak }));
vi.mock('./conferenceApi', () => ({
  getConferences,
  ConferenceRequestError: class ConferenceRequestError extends Error {},
}));

import ConferenceList from './ConferenceList';

const CATALOG = {
  conferences: [{
    id: 'conference-1',
    name: 'Computing Conference',
    description: 'Annual research conference',
    submissionDeadline: '2999-01-01T12:00:00Z',
  }],
  canCreate: true,
};

beforeEach(() => {
  keycloak.authenticated = true;
  getConferences.mockResolvedValue(CATALOG);
});

describe('ConferenceList', () => {
  it('asks anonymous visitors to log in instead of loading conferences', async () => {
    keycloak.authenticated = false;

    render(<ConferenceList />);

    expect(screen.getByText(/log in to view conferences/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Log in' }));
    expect(keycloak.login).toHaveBeenCalledOnce();
    expect(getConferences).not.toHaveBeenCalled();
  });

  it('shows the creation form to a chair', async () => {
    render(<ConferenceList />);

    expect(await screen.findByRole('heading', { name: 'Create a conference' })).toBeInTheDocument();
    expect(screen.getByText('Computing Conference')).toBeInTheDocument();
    expect(screen.queryByText(/only chairs/i)).not.toBeInTheDocument();
  });

  it('hides the creation form from a logged-in non-chair', async () => {
    getConferences.mockResolvedValue({ ...CATALOG, canCreate: false });

    render(<ConferenceList />);

    expect(await screen.findByText('Computing Conference')).toBeInTheDocument();
    expect(screen.getByText(/only chairs can create a conference/i)).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Create a conference' })).not.toBeInTheDocument();
  });
});
