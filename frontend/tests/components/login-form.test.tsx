import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LoginForm } from "@/features/auth/login-form";

function renderForm(onSubmit = vi.fn()) {
  render(<LoginForm pending={false} serverError={null} onSubmit={onSubmit} />);
  return onSubmit;
}

describe("LoginForm", () => {
  it("shows field-level validation instead of submitting empty credentials", async () => {
    const onSubmit = renderForm();

    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByText("Enter a valid email address")).toBeInTheDocument();
    expect(await screen.findByText("Password is required")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("submits trimmed credentials through the provided handler", async () => {
    const onSubmit = renderForm();

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "  trader@example.com  " },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "correct horse battery staple" },
    });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() =>
      expect(onSubmit).toHaveBeenCalledWith({
        email: "trader@example.com",
        password: "correct horse battery staple",
      }),
    );
  });

  it("renders a server error as an alert and keeps the form usable", () => {
    render(
      <LoginForm
        pending={false}
        serverError="Email or password is incorrect."
        onSubmit={vi.fn()}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Email or password is incorrect.");
    expect(screen.getByRole("button", { name: /sign in/i })).toBeEnabled();
  });
});
