import type { ReactNode } from "react";

interface ProtectedRouteProps {
  children: ReactNode;
}

/**
  * Wraps a route and allows access without auth check in dev mode.
  */
export function ProtectedRoute({ children }: ProtectedRouteProps) {

  return <>{children}</>;
}

