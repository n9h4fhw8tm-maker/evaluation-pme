import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { Canard } from "./Canard";

describe("Canard", () => {
  it("cancane au clic", async () => {
    render(<Canard />);
    expect(screen.queryByText("Coin coin !")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Canard" }));
    expect(screen.getByText("Coin coin !")).toBeInTheDocument();
  });
});
