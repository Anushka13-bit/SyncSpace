import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { ProtectedRoute } from "../components/ProtectedRoute";
import { AuthContext, type AuthContextValue } from "../context/AuthContext";

function renderWithAuth(
  authOverrides: Partial<AuthContextValue>,
  initialPath = "/workspaces"
) {
  const value: AuthContextValue = {
    session: null,
    user: null,
    accessToken: null,
    loading: false,
    configured: true,
    signIn: vi.fn(),
    signUp: vi.fn(),
    signOut: vi.fn(),
    ...authOverrides,
  };

  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <AuthContext.Provider value={value}>
        <Routes>
          <Route path="/login" element={<div>Login Page</div>} />
          <Route element={<ProtectedRoute />}>
            <Route path="/workspaces" element={<div>Workspaces Dashboard</div>} />
          </Route>
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>
  );
}

describe("ProtectedRoute", () => {
  it("shows loading indicator while session is resolving", () => {
    renderWithAuth({ loading: true });
    expect(
      screen.getByText(/checking authentication session/i)
    ).toBeInTheDocument();
  });

  it("redirects unauthenticated users to /login", () => {
    renderWithAuth({ user: null, loading: false });
    expect(screen.getByText("Login Page")).toBeInTheDocument();
  });

  it("renders protected route content for authenticated users", () => {
    renderWithAuth({
      user: { id: "user-1", email: "dev@syncspace.dev" } as AuthContextValue["user"],
      accessToken: "jwt-token",
      loading: false,
    });
    expect(screen.getByText("Workspaces Dashboard")).toBeInTheDocument();
  });
});
