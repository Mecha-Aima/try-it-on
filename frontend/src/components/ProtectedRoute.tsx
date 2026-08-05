import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { authClient } from "../auth";

interface ProtectedRouteProps {
  children: ReactNode;
}

/**
 * Wraps a route and redirects unauthenticated users to /auth.
 * Uses Neon Auth getSession — renders null while checking.
 */
export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const [loading, setLoading] = useState(true);
  const [authenticated, setAuthenticated] = useState(false);

  useEffect(() => {
    authClient
      .getSession()
      .then((res) => {
        setAuthenticated(!!res.data);
      })
      .catch(() => {
        setAuthenticated(false);
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  if (loading) return null;

  if (!authenticated) {
    return <Navigate to="/auth" replace />;
  }

  return <>{children}</>;
}
