export function OverrunWarning({ message }: { message: string | null }) {
  if (message === null) return null;
  return (
    <p className="overrun" role="alert">
      {message}
    </p>
  );
}
