import { useEffect, useId, useRef, type PropsWithChildren } from 'react';

export type ModalProps = PropsWithChildren<{
  open: boolean;
  title: string;
  onClose: () => void;
}>;

export function Modal({ open, ...props }: ModalProps) {
  return open ? <OpenModal {...props} /> : null;
}

function OpenModal({ title, onClose, children }: Omit<ModalProps, 'open'>) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby={titleId}
      // Escape: ask the parent instead of letting the browser close the dialog by itself.
      // The target check ignores `cancel` events bubbling up from file inputs.
      onCancel={(event) => {
        if (event.target !== event.currentTarget) return;
        event.preventDefault();
        onClose();
      }}
      // Browsers may still force a close (second Escape). This also fires late for the close()
      // in the effect cleanup, when the dialog is open again.
      onClose={() => {
        if (ref.current?.open) return;
        onClose();
        // Reopen if the parent kept the modal mounted.
        setTimeout(() => {
          if (ref.current && !ref.current.open) ref.current.showModal();
        });
      }}
    >
      <header className="modal-header">
        <h2 id={titleId}>{title}</h2>
        <button type="button" onClick={onClose} aria-label="Zatvori">
          ×
        </button>
      </header>
      {children}
    </dialog>
  );
}
