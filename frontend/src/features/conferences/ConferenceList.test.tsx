import { fireEvent, render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { keycloak, getConferences, updateConferenceDeadlines } = vi.hoisted(() => ({
  keycloak: {
    authenticated: true,
    login: vi.fn(),
  },
  getConferences: vi.fn(),
  updateConferenceDeadlines: vi.fn(),
}));

vi.mock('../../auth', () => ({ keycloak }));
vi.mock('./conferenceApi', () => ({
  getConferences,
  updateConferenceDeadlines,
  ConferenceRequestError: class ConferenceRequestError extends Error {
    constructor(message: string, public readonly fields = {}) {
      super(message);
    }
  },
}));

import ConferenceList from './ConferenceList';
import { ConferenceRequestError } from './conferenceApi';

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
  vi.clearAllMocks();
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
    expect(screen.queryByRole('button', { name: /edit deadlines/i })).not.toBeInTheDocument();
  });

  it('prefills both deadlines and saves only the deadline the chair edits', async () => {
    const conference = {
      ...CATALOG.conferences[0],
      canViewSubmissions: true,
      submissionDeadline: '2026-11-16T12:00:37Z',
      reviewDeadline: '2026-11-20T12:00:00Z',
    };
    getConferences.mockResolvedValue({ ...CATALOG, conferences: [conference] });
    const editedTime = '2026-11-27T16:30';
    const newDeadline = new Date(editedTime).toISOString();
    updateConferenceDeadlines.mockResolvedValue({ ...conference, reviewDeadline: newDeadline });

    const { container } = render(<ConferenceList />);
    fireEvent.click(await screen.findByRole('button', { name: /edit deadlines/i }));
    const form = screen.getByRole('form', { name: 'Edit deadlines for Computing Conference' });
    const submission = within(form).getByLabelText('Submission deadline');
    const review = within(form).getByLabelText('Review deadline');
    expect(submission).toHaveValue(localInputValue(conference.submissionDeadline));
    expect(review).toHaveValue(localInputValue(conference.reviewDeadline));
    fireEvent.change(review, { target: { value: editedTime } });
    fireEvent.click(within(form).getByRole('button', { name: 'Save deadlines' }));

    expect(await screen.findByText(/deadlines updated/i)).toBeInTheDocument();
    expect(updateConferenceDeadlines).toHaveBeenCalledWith(conference.id, { reviewDeadline: newDeadline });
    const dates = Array.from(container.querySelectorAll('time'), (time) => time.dateTime);
    expect(dates).toEqual([conference.submissionDeadline, newDeadline]);
  });

  it('requires a legacy review deadline and shows the saved deadlines after reloading', async () => {
    const conference = {
      ...CATALOG.conferences[0],
      canViewSubmissions: true,
      reviewDeadline: null,
    };
    const submissionInput = '2999-01-02T12:30';
    const reviewInput = '2999-01-03T15:00';
    const saved = {
      ...conference,
      submissionDeadline: new Date(submissionInput).toISOString(),
      reviewDeadline: new Date(reviewInput).toISOString(),
    };
    getConferences.mockResolvedValueOnce({ ...CATALOG, conferences: [conference] });
    updateConferenceDeadlines.mockResolvedValueOnce(saved);

    const firstPage = render(<ConferenceList />);
    fireEvent.click(await screen.findByRole('button', { name: /edit deadlines/i }));
    const form = screen.getByRole('form', { name: 'Edit deadlines for Computing Conference' });
    const submission = within(form).getByLabelText('Submission deadline');
    const review = within(form).getByLabelText('Review deadline');
    expect(review).toBeRequired();
    expect(review).toHaveValue('');
    fireEvent.change(submission, { target: { value: submissionInput } });
    fireEvent.change(review, { target: { value: reviewInput } });
    fireEvent.click(within(form).getByRole('button', { name: 'Save deadlines' }));

    expect(await screen.findByText(/deadlines updated/i)).toBeInTheDocument();
    expect(updateConferenceDeadlines).toHaveBeenCalledWith(conference.id, {
      submissionDeadline: saved.submissionDeadline,
      reviewDeadline: saved.reviewDeadline,
    });
    expect(Array.from(firstPage.container.querySelectorAll('time'), (time) => time.dateTime))
      .toEqual([saved.submissionDeadline, saved.reviewDeadline]);
    firstPage.unmount();

    getConferences.mockResolvedValueOnce({ ...CATALOG, conferences: [saved] });
    const reloadedPage = render(<ConferenceList />);
    await screen.findByRole('button', { name: /edit deadlines/i });
    expect(Array.from(reloadedPage.container.querySelectorAll('time'), (time) => time.dateTime))
      .toEqual([saved.submissionDeadline, saved.reviewDeadline]);
  });

  it('keeps the active conference editor open while a save is pending', async () => {
    const first = {
      ...CATALOG.conferences[0],
      canViewSubmissions: true,
      reviewDeadline: '2999-01-02T12:00:00Z',
    };
    const second = { ...first, id: 'conference-2', name: 'Second Conference' };
    getConferences.mockResolvedValue({ ...CATALOG, conferences: [first, second] });
    let finishSave!: (conference: typeof first) => void;
    updateConferenceDeadlines.mockReturnValueOnce(new Promise<typeof first>((resolve) => {
      finishSave = resolve;
    }));

    render(<ConferenceList />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit deadlines for Computing Conference' }));
    const form = screen.getByRole('form', { name: 'Edit deadlines for Computing Conference' });
    const editedTime = '2999-01-03T10:00';
    fireEvent.change(within(form).getByLabelText('Review deadline'), { target: { value: editedTime } });
    fireEvent.click(within(form).getByRole('button', { name: 'Save deadlines' }));

    const otherEditor = screen.getByRole('button', { name: 'Edit deadlines for Second Conference' });
    expect(otherEditor).toBeDisabled();
    fireEvent.click(otherEditor);
    expect(form).toBeInTheDocument();
    expect(screen.queryByRole('form', { name: 'Edit deadlines for Second Conference' })).not.toBeInTheDocument();
    finishSave({ ...first, reviewDeadline: new Date(editedTime).toISOString() });

    expect(await screen.findByText('Deadlines updated for Computing Conference.')).toBeInTheDocument();
    expect(otherEditor).toBeEnabled();
    fireEvent.click(otherEditor);
    expect(screen.getByRole('form', { name: 'Edit deadlines for Second Conference' })).toBeInTheDocument();
  });

  it('keeps the editor open and shows the server field error after a failed save', async () => {
    const conference = {
      ...CATALOG.conferences[0],
      canViewSubmissions: true,
      reviewDeadline: '2999-01-02T12:00:00Z',
    };
    getConferences.mockResolvedValue({ ...CATALOG, conferences: [conference] });
    updateConferenceDeadlines.mockRejectedValue(new ConferenceRequestError('Check the highlighted fields.', {
      reviewDeadline: 'The review deadline must be later than the submission deadline.',
    }));

    const { container } = render(<ConferenceList />);
    fireEvent.click(await screen.findByRole('button', { name: /edit deadlines/i }));
    const form = screen.getByRole('form', { name: 'Edit deadlines for Computing Conference' });
    const review = within(form).getByLabelText('Review deadline');
    fireEvent.change(review, { target: { value: '2998-12-30T10:00' } });
    fireEvent.click(within(form).getByRole('button', { name: 'Save deadlines' }));

    expect(await within(form).findByRole('alert')).toHaveTextContent('Check the highlighted fields.');
    expect(review).toHaveAttribute('aria-invalid', 'true');
    expect(within(form).getByText(/review deadline must be later/i)).toBeInTheDocument();
    expect(container.querySelectorAll('time')[1]?.dateTime).toBe(conference.reviewDeadline);
    expect(screen.queryByText(/deadlines updated/i)).not.toBeInTheDocument();
  });
});

function localInputValue(isoDate: string): string {
  const date = new Date(isoDate);
  const pad = (value: number) => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}
