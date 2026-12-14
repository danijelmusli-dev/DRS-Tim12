export interface ErrorMessageProps {
  message: string | null | undefined;
  onRetry?: () => void;
}

export function ErrorMessage({ message, onRetry }: ErrorMessageProps) {
  if (!message) return null;
  return (
    <div role="alert" className="error-message">
      <p>{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry}>
          Pokušaj ponovo
        </button>
      )}
    </div>
  );
}
