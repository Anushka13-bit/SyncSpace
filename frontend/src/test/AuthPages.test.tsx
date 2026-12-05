import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthContextValue } from "../context/AuthContext";
import { LoginPage } from "../pages/LoginPage";
import { RegisterPage } from "../pages/RegisterPage";

function makeAuth(overrides: Partial<AuthContextValue> = {}): AuthContextValue {
  return {
    session: null,
    user: null,
    accessToken: null,
    loading: false,
    configured: true,
    signIn: vi.fn().mockResolvedValue(undefined),
    signUp: vi.fn().mockResolvedValue({ needsEmailConfirmation: false }),
    signOut: vi.fn().mockResolvedValue(undefined),
    ...overrides,
  };
}

describe("Auth pages", () => {
  it("submits login credentials and surfaces auth errors", async () => {
    const signIn = vi.fn().mockRejectedValue(new Error("Invalid login credentials"));
    render(
      <MemoryRouter>
        <AuthContext.Provider value={makeAuth({ signIn })}>
          <LoginPage />
        </AuthContext.Provider>
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "alice@syncspace.dev" },
    });
    fireEvent.change(screen.getByLabelText(/password/i), {
      target: { value: "secret123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(signIn).toHaveBeenCalledWith("alice@syncspace.dev", "secret123");
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Invalid login credentials"
      );
    });
  });

  it("validates username format before calling signUp", async () => {
    const signUp = vi.fn();
    render(
      <MemoryRouter>
        <AuthContext.Provider value={makeAuth({ signUp })}>
          <RegisterPage />
        </AuthContext.Provider>
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText(/username/i), {
      target: { value: "bad name!" },
    });
    fireEvent.change(screen.getByLabelText(/email/i), {
      target: { value: "alice@syncspace.dev" },
    });
    fireEvent.change(screen.getByLabelText(/password/i), {
      target: { value: "secret123" },
    });
    fireEvent.click(screen.getByRole("button", { name: /create account/i }));

    expect(signUp).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent(
      /username must be 3-30 characters/i
    );
  });
});
