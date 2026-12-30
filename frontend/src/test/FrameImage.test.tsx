import { act, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FrameImage } from "../components/FrameImage";

const { fetchFrameImageToken } = vi.hoisted(() => ({ fetchFrameImageToken: vi.fn() }));

vi.mock("../services/api", () => ({
  fetchFrameImageToken: (...args: unknown[]) => fetchFrameImageToken(...args),
  frameImageUrl: (frameId: string, token: string) => `/api/frames/${frameId}/image?token=${token}`,
}));

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

describe("FrameImage frame-bound tokens", () => {
  beforeEach(() => fetchFrameImageToken.mockReset());

  it("never reuses the previous frame token when the frame id changes", async () => {
    const frameOne = deferred<string>();
    const frameTwo = deferred<string>();
    fetchFrameImageToken.mockImplementation((frameId: string) =>
      frameId === "frame-one" ? frameOne.promise : frameTwo.promise,
    );

    const { rerender } = render(<FrameImage frameId="frame-one" alt="Patrol frame one" />);
    await waitFor(() => expect(fetchFrameImageToken).toHaveBeenCalledWith("frame-one"));
    await act(async () => frameOne.resolve("token-one"));

    const image = screen.getByAltText("Patrol frame one");
    await waitFor(() => expect(image).toHaveAttribute(
      "src", "/api/frames/frame-one/image?token=token-one",
    ));

    rerender(<FrameImage frameId="frame-two" alt="Patrol frame two" />);
    const nextImage = screen.getByAltText("Patrol frame two");
    expect(nextImage).not.toHaveAttribute("src");

    await waitFor(() => expect(fetchFrameImageToken).toHaveBeenCalledWith("frame-two"));
    await act(async () => frameTwo.resolve("token-two"));
    await waitFor(() => expect(nextImage).toHaveAttribute(
      "src", "/api/frames/frame-two/image?token=token-two",
    ));
    expect(nextImage.getAttribute("src")).not.toContain("token-one");
  });

  it("shows the unavailable state after the current frame image fails", async () => {
    fetchFrameImageToken.mockResolvedValue("valid-token");
    render(<FrameImage frameId="frame-current" alt="Current patrol frame" />);
    const image = await screen.findByAltText("Current patrol frame");
    await waitFor(() => expect(image).toHaveAttribute("src", expect.stringContaining("valid-token")));
    await act(async () => { image.dispatchEvent(new Event("error", { bubbles: false })); });
    expect(await screen.findByText("Image unavailable")).toBeInTheDocument();
  });
});
