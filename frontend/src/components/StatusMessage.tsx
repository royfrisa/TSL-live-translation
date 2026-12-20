import type { ReactNode } from "react";

export type StatusVariant = "info" | "success" | "warning" | "error";

interface StatusMessageProps {
  variant?: StatusVariant;
  title?: string;
  children: ReactNode;
  /** Optional control, e.g. a retry button. */
  action?: ReactNode;
}

/**
 * Inline status/notice box. Errors are announced assertively (`alert`);
 * everything else politely (`status`).
 */
export default function StatusMessage({
  variant = "info",
  title,
  children,
  action,
}: StatusMessageProps) {
  return (
    <div
      className={`status-message status-message-${variant}`}
      role={variant === "error" ? "alert" : "status"}
    >
      {title && <strong className="status-message-title">{title}</strong>}
      <div className="status-message-body">{children}</div>
      {action && <div className="status-message-action">{action}</div>}
    </div>
  );
}
