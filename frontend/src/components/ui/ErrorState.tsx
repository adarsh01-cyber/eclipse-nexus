import * as React from "react";
import { AlertTriangle } from "lucide-react";
import { cn } from "@/components/ui/cn";

interface ErrorStateProps extends React.HTMLAttributes<HTMLDivElement> {
  title?: string;
  /** The thrown error or a string message. */
  error?: Error | string | null;
  /** Optional retry callback rendered as a button. */
  onRetry?: () => void;
}

/**
 * ErrorState — placeholder shown when an API fetch fails.
 * Displays the actual error message; never fabricates an explanation.
 */
export function ErrorState({
  title = "Something went wrong",
  error,
  onRetry,
  className,
  ...props
}: ErrorStateProps) {
  const msg =
    error instanceof Error
      ? error.message
      : typeof error === "string"
        ? error
        : null;
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-md border border-red-200 bg-red-50/50 px-4 py-6 text-center",
        className,
      )}
      {...props}
    >
      <AlertTriangle className="mb-2 h-5 w-5 text-red-500" aria-hidden />
      <div className="text-sm font-medium text-red-900">{title}</div>
      {msg ? (
        <p className="mt-1 max-w-xs break-words text-xs text-red-700">{msg}</p>
      ) : null}
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded-md border border-red-300 bg-white px-3 py-1 text-xs font-medium text-red-700 hover:bg-red-50"
        >
          Retry
        </button>
      ) : null}
    </div>
  );
}
