import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { StrictMode } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { ErrorMessage, Modal, Pagination, Spinner, TextField } from './index';

describe('TextField', () => {
  it('links the label and the error to the input', () => {
    render(<TextField label="Naziv" error="Obavezno polje" />);
    const input = screen.getByLabelText('Naziv');
    expect(input).toBeInvalid();
    expect(input).toHaveAccessibleDescription('Obavezno polje');
  });

  it('is valid without an error', () => {
    render(<TextField label="Naziv" />);
    expect(screen.getByLabelText('Naziv')).toBeValid();
  });
});

describe('Modal', () => {
  it('renders nothing while closed', () => {
    render(
      <Modal open={false} title="Brisanje" onClose={() => {}}>
        sadržaj
      </Modal>,
    );
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('stays open in StrictMode and closes through the button', async () => {
    const onClose = vi.fn();
    render(
      <StrictMode>
        <Modal open title="Brisanje" onClose={onClose}>
          sadržaj
        </Modal>
      </StrictMode>,
    );
    expect(screen.getByRole('dialog', { name: 'Brisanje' })).toBeInTheDocument();
    // Let the late `close` event from the StrictMode cleanup arrive.
    await new Promise((resolve) => setTimeout(resolve));
    expect(onClose).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Zatvori' }));
    expect(onClose).toHaveBeenCalledOnce();
  });

  it('reports a close made by the browser (Escape)', async () => {
    const onClose = vi.fn();
    render(
      <Modal open title="Brisanje" onClose={onClose}>
        sadržaj
      </Modal>,
    );
    screen.getByRole<HTMLDialogElement>('dialog').close();
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce());
  });
});

describe('Modal when the parent refuses to close', () => {
  function renderStubborn() {
    const onClose = vi.fn();
    render(
      <Modal open title="Brisanje" onClose={onClose}>
        <input type="file" aria-label="Slika" />
      </Modal>,
    );
    return { onClose, dialog: screen.getByRole<HTMLDialogElement>('dialog') };
  }

  it('asks the parent on Escape and stays open', () => {
    const { onClose, dialog } = renderStubborn();
    const notPrevented = fireEvent(dialog, new Event('cancel', { cancelable: true }));
    expect(notPrevented).toBe(false);
    expect(onClose).toHaveBeenCalledOnce();
    expect(dialog.open).toBe(true);
  });

  it('reopens after a forced close', async () => {
    const { onClose, dialog } = renderStubborn();
    dialog.close();
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce());
    await waitFor(() => expect(dialog.open).toBe(true));
  });

  it('ignores a cancelled file picker', () => {
    const { onClose } = renderStubborn();
    fireEvent(screen.getByLabelText('Slika'), new Event('cancel', { bubbles: true }));
    expect(onClose).not.toHaveBeenCalled();
  });
});

describe('Pagination', () => {
  it('is hidden when there is only one page', () => {
    const { container } = render(<Pagination page={1} pages={1} onPageChange={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('moves between pages and disables the edges', async () => {
    const onPageChange = vi.fn();
    render(<Pagination page={1} pages={3} onPageChange={onPageChange} />);
    expect(screen.getByRole('button', { name: 'Prethodna' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Sledeća' }));
    expect(onPageChange).toHaveBeenCalledWith(2);
  });

  it('leads back from a page past the end', async () => {
    const onPageChange = vi.fn();
    render(<Pagination page={3} pages={1} onPageChange={onPageChange} />);
    await userEvent.click(screen.getByRole('button', { name: 'Prethodna' }));
    expect(onPageChange).toHaveBeenCalledWith(1);
  });
});

describe('ErrorMessage and Spinner', () => {
  it('offers a retry', async () => {
    const onRetry = vi.fn();
    render(<ErrorMessage message="Greška" onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Greška');
    await userEvent.click(screen.getByRole('button', { name: 'Pokušaj ponovo' }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it('renders no alert without a message', () => {
    render(<ErrorMessage message={null} />);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('announces loading', () => {
    render(<Spinner />);
    expect(screen.getByRole('status')).toHaveTextContent('Učitavanje');
  });
});
